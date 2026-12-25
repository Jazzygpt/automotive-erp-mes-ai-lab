// Slot detector: works out which rack slots are full using ONLY the dots.
// Reads scan.pcd, writes result.json. It never opens truth.json.
//
// For each slot:
//   1. Keep only the dots inside that slot's space (this drops floor, posts, shelves, wall)
//   2. Group dots that sit close together, and keep the biggest group
//   3. A big, tall enough group = carton. Its height gives the fill level.
//   4. No carton found? Only say EMPTY if the beams really got into the slot.
//      If something stood in the way, say UNKNOWN.
#include <algorithm>
#include <cmath>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

#include <pcl/filters/crop_box.h>
#include <pcl/io/pcd_io.h>
#include <pcl/point_types.h>
#include <pcl/search/kdtree.h>
#include <pcl/segmentation/extract_clusters.h>

using Cloud = pcl::PointCloud<pcl::PointXYZ>;

// Rack layout in metres. A real site knows this from its rack drawing.
constexpr int   kCols = 4, kRows = 3;
constexpr float kSlotW = 1.0f, kSlotH = 0.8f, kDepth = 0.8f;
constexpr float kRackY = 2.0f, kFirstShelf = 0.2f;
constexpr float kShelfThickness = 0.05f;
constexpr float kSensorZ = 1.4f;        // height the sensor is mounted at

// Detector settings
constexpr float kMargin = 0.06f;        // stay this far from posts and shelves
constexpr float kGroupDistance = 0.08f; // dots closer than this belong together
constexpr int   kMinDots = 50;          // fewer dots than this is not a carton
constexpr float kMinCarton = 0.15f;     // shorter than this is shelf noise, not a carton
constexpr float kInFront = 0.25f;       // a dot this far in front of the rack = a blocker
constexpr float kLookBand = 0.25f;      // cartons stand on the shelf, so check this height
constexpr float kMaxBlocked = 0.20f;    // more than this hidden = we cannot say EMPTY
constexpr int   kMinBeams = 100;        // fewer beams than this = we did not really look

// Dots inside one slot, trimmed so the posts and shelves are left out
Cloud::Ptr dotsInSlot(const Cloud::Ptr& scan, int row, int col) {
    const float x = col * kSlotW, z = kFirstShelf + row * kSlotH;
    pcl::CropBox<pcl::PointXYZ> crop;
    crop.setInputCloud(scan);
    crop.setMin({x + kMargin, kRackY + kMargin, z + kMargin, 1});
    crop.setMax({x + kSlotW - kMargin, kRackY + kDepth, z + kSlotH - kShelfThickness - kMargin, 1});
    Cloud::Ptr inside(new Cloud);
    crop.filter(*inside);
    return inside;
}

// Heights of the dots in the biggest group (empty if no group is big enough)
std::vector<float> biggestGroupHeights(const Cloud::Ptr& dots) {
    if (dots->size() < static_cast<size_t>(kMinDots)) return {};
    pcl::search::KdTree<pcl::PointXYZ>::Ptr tree(new pcl::search::KdTree<pcl::PointXYZ>);
    tree->setInputCloud(dots);
    std::vector<pcl::PointIndices> groups;      // PCL returns the biggest first
    pcl::EuclideanClusterExtraction<pcl::PointXYZ> finder;
    finder.setClusterTolerance(kGroupDistance);
    finder.setMinClusterSize(kMinDots);
    finder.setSearchMethod(tree);
    finder.setInputCloud(dots);
    finder.extract(groups);
    std::vector<float> heights;
    if (!groups.empty())
        for (int i : groups.front().indices) heights.push_back((*dots)[i].z);
    return heights;
}

// How well could the sensor see into a slot?
struct View {
    int beams = 0, blocked = 0;         // whole slot
    int lowBeams = 0, lowBlocked = 0;   // just above the shelf, where a carton must stand
};

// Follow each dot's beam to the rack front to find the slot it was aimed at.
// If the dot is well in front of the rack, something stopped the beam early.
std::vector<View> viewOfSlots(const Cloud& scan) {
    std::vector<View> views(kRows * kCols);
    for (const auto& p : scan) {
        if (p.y < 0.1f) continue;
        const float zAtRack = kSensorZ + (p.z - kSensorZ) * kRackY / p.y;
        const int col = static_cast<int>(std::floor(p.x / kSlotW));
        const int row = static_cast<int>(std::floor((zAtRack - kFirstShelf) / kSlotH));
        if (col < 0 || col >= kCols || row < 0 || row >= kRows) continue;
        View& v = views[row * kCols + col];
        const bool stopped = p.y < kRackY - kInFront;
        const float aboveShelf = zAtRack - kFirstShelf - row * kSlotH;
        ++v.beams;
        v.blocked += stopped;
        if (aboveShelf < kLookBand) { ++v.lowBeams; v.lowBlocked += stopped; }
    }
    return views;
}

int main() try {
    Cloud::Ptr scan(new Cloud);
    if (pcl::io::loadPCDFile("scan.pcd", *scan) < 0 || scan->empty())
        throw std::runtime_error("cannot read scan.pcd - run rack_sim first");

    const std::vector<View> views = viewOfSlots(*scan);
    std::ofstream out("result.json");
    out << "{\"slots\": [\n";
    for (int row = 0; row < kRows; ++row)
        for (int col = 0; col < kCols; ++col) {
            const View& v = views[row * kCols + col];
            std::vector<float> h = biggestGroupHeights(dotsInSlot(scan, row, col));
            float top = 0;                      // carton height above its shelf
            if (!h.empty()) {
                // 98th percentile, so one stray dot cannot set the height
                const size_t k = h.size() * 98 / 100;
                std::nth_element(h.begin(), h.begin() + k, h.end());
                top = h[k] - kFirstShelf - row * kSlotH;
            }
            const float hidden = v.beams ? float(v.blocked) / v.beams : 1.0f;
            const float lowHidden = v.lowBeams ? float(v.lowBlocked) / v.lowBeams : 1.0f;

            std::string state = "EMPTY";
            if (top >= kMinCarton) state = "OCCUPIED";
            else if (v.lowBeams < kMinBeams || lowHidden > kMaxBlocked) state = "UNKNOWN";

            out << "  {\"id\": \"R" << row + 1 << "C" << col + 1 << "\", \"state\": \"" << state
                << "\", \"fill\": ";
            // Partly hidden carton: we know it is there, but not how tall it is
            if (state == "EMPTY") out << 0;
            else if (state == "OCCUPIED" && hidden <= kMaxBlocked)
                out << std::clamp(top / kSlotH, 0.0f, 1.0f);
            else out << "null";
            out << ", \"hidden\": " << hidden << ", \"dots\": " << h.size()
                << (row == kRows - 1 && col == kCols - 1 ? "}\n" : "},\n");
        }
    out << "]}\n";
    out.close();
    if (!out) throw std::runtime_error("could not write result.json");
} catch (const std::exception& e) {
    std::cerr << "Error: " << e.what() << '\n';
    return 1;
}
