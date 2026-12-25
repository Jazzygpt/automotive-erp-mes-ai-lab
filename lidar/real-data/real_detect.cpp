// Real-scan detector: finds the floor, removes it, and groups what is left into objects.
// Unlike slot_detect, it knows nothing about the building: no rack drawing, no positions.
//
//   real_detect <out folder> <scan.bin> [more scans...]
//
// Input: one Velodyne scan per file, 4 floats per dot (x, y, z, brightness), sensor at 0,0,0.
// Output per scan: <name>.json (floor and objects) and <name>.ids (object number of every dot:
//   -1 floor, -2 not looked at, -3 loose dot or wall, 0.. object).
#include <algorithm>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <vector>

#include <pcl/ModelCoefficients.h>
#include <pcl/point_types.h>
#include <pcl/search/kdtree.h>
#include <pcl/segmentation/extract_clusters.h>
#include <pcl/segmentation/sac_segmentation.h>

using Cloud = pcl::PointCloud<pcl::PointXYZ>;
namespace fs = std::filesystem;

struct Settings {
    float range = 12.0f;        // look this far, metres
    float floorBand = 0.08f;    // dots this close to the floor are floor
    float maxHeight = 3.0f;     // ignore ceiling, lamps, high racking
    float gap = 0.30f;          // dots closer than this belong together
    int   minDots = 15;         // fewer is not an object
    float wallLength = 4.0f;    // a flat upright surface at least this long is a wall
    bool  removeWalls = true;
};

struct Floor { bool found = false; float a = 0, b = 0, c = 1, d = 0; int dots = 0; };

Cloud::Ptr readScan(const std::string& path, size_t& bad) {
    std::ifstream in(path, std::ios::binary | std::ios::ate);
    if (!in) throw std::runtime_error("cannot open " + path);
    const auto bytes = static_cast<size_t>(in.tellg());
    if (bytes == 0 || bytes % 16 != 0) throw std::runtime_error("not a whole number of dots: " + path);
    std::vector<float> raw(bytes / 4);
    in.seekg(0);
    in.read(reinterpret_cast<char*>(raw.data()), static_cast<std::streamsize>(bytes));
    Cloud::Ptr cloud(new Cloud);
    bad = 0;
    for (size_t i = 0; i < raw.size(); i += 4) {
        pcl::PointXYZ p(raw[i], raw[i + 1], raw[i + 2]);
        if (!std::isfinite(p.x) || !std::isfinite(p.y) || !std::isfinite(p.z)) {
            ++bad;                      // keep the place, so dot numbers still match the file
            p = pcl::PointXYZ(1e6f, 1e6f, 1e6f);
        }
        cloud->push_back(p);
    }
    return cloud;
}

// The floor is the biggest nearly level surface well below the sensor.
Floor findFloor(const Cloud::Ptr& cloud, const Settings& s) {
    pcl::PointIndices::Ptr low(new pcl::PointIndices);
    for (size_t i = 0; i < cloud->size(); ++i) {
        const auto& p = (*cloud)[i];
        if (p.z < -0.5f && p.z > -1.6f && std::hypot(p.x, p.y) < s.range)
            low->indices.push_back(static_cast<int>(i));
    }
    Floor f;
    if (low->indices.size() < 50) return f;
    pcl::SACSegmentation<pcl::PointXYZ> seg;
    seg.setModelType(pcl::SACMODEL_PERPENDICULAR_PLANE);
    seg.setMethodType(pcl::SAC_RANSAC);
    seg.setAxis(Eigen::Vector3f::UnitZ());
    seg.setEpsAngle(8.0 * M_PI / 180.0);
    seg.setDistanceThreshold(0.05);
    seg.setMaxIterations(500);
    seg.setInputCloud(cloud);
    seg.setIndices(low);
    pcl::ModelCoefficients m;
    pcl::PointIndices in;
    seg.segment(in, m);
    if (in.indices.size() < 50) return f;
    const float sign = m.values[2] < 0 ? -1.0f : 1.0f;      // make "up" positive
    return {true, sign * m.values[0], sign * m.values[1], sign * m.values[2], sign * m.values[3],
            static_cast<int>(in.indices.size())};
}

// Take out long flat upright surfaces, so an object beside a wall is not glued to it.
void removeWalls(const Cloud::Ptr& cloud, std::vector<int>& idx, const Settings& s) {
    for (int round = 0; round < 6 && idx.size() > 100; ++round) {
        pcl::SACSegmentation<pcl::PointXYZ> seg;
        seg.setModelType(pcl::SACMODEL_PARALLEL_PLANE);     // contains the up direction
        seg.setMethodType(pcl::SAC_RANSAC);
        seg.setAxis(Eigen::Vector3f::UnitZ());
        seg.setEpsAngle(5.0 * M_PI / 180.0);
        seg.setDistanceThreshold(0.05);
        seg.setMaxIterations(400);
        seg.setInputCloud(cloud);
        pcl::PointIndices::Ptr rest(new pcl::PointIndices);
        rest->indices = idx;
        seg.setIndices(rest);
        pcl::ModelCoefficients m;
        pcl::PointIndices in;
        seg.segment(in, m);
        if (in.indices.size() < 80) return;

        // Along the surface, keep only the longest stretch without a big hole
        const float n = std::hypot(m.values[0], m.values[1]);
        if (n < 1e-6f) return;
        const float dx = -m.values[1] / n, dy = m.values[0] / n;
        std::vector<std::pair<float, int>> along;
        for (int i : in.indices) along.emplace_back((*cloud)[i].x * dx + (*cloud)[i].y * dy, i);
        std::sort(along.begin(), along.end());
        size_t bestFrom = 0, bestTo = 0, from = 0;
        float best = 0;
        for (size_t i = 1; i <= along.size(); ++i) {
            if (i < along.size() && along[i].first - along[i - 1].first < 0.6f) continue;
            const float length = along[i - 1].first - along[from].first;
            if (length > best) { best = length; bestFrom = from; bestTo = i; }
            from = i;
        }
        if (best < s.wallLength) return;
        std::vector<int> wall;
        for (size_t i = bestFrom; i < bestTo; ++i) wall.push_back(along[i].second);
        std::sort(wall.begin(), wall.end());
        std::vector<int> left;
        std::set_difference(idx.begin(), idx.end(), wall.begin(), wall.end(), std::back_inserter(left));
        idx.swap(left);
    }
}

void process(const std::string& path, const fs::path& outDir, const Settings& s) {
    size_t bad = 0;
    const Cloud::Ptr cloud = readScan(path, bad);
    const Floor f = findFloor(cloud, s);
    std::vector<int> label(cloud->size(), -2);
    std::vector<pcl::PointIndices> groups;

    if (f.found) {
        std::vector<int> idx;
        for (size_t i = 0; i < cloud->size(); ++i) {
            const auto& p = (*cloud)[i];
            if (std::hypot(p.x, p.y) > s.range) continue;
            const float height = f.a * p.x + f.b * p.y + f.c * p.z + f.d;
            if (height > s.maxHeight) continue;
            if (height < s.floorBand) { label[i] = -1; continue; }
            label[i] = -3;
            idx.push_back(static_cast<int>(i));
        }
        if (s.removeWalls) removeWalls(cloud, idx, s);
        if (!idx.empty()) {
            pcl::IndicesPtr use(new std::vector<int>(idx));
            pcl::search::KdTree<pcl::PointXYZ>::Ptr tree(new pcl::search::KdTree<pcl::PointXYZ>);
            tree->setInputCloud(cloud, use);
            pcl::EuclideanClusterExtraction<pcl::PointXYZ> finder;
            finder.setClusterTolerance(s.gap);
            finder.setMinClusterSize(s.minDots);
            finder.setSearchMethod(tree);
            finder.setInputCloud(cloud);
            finder.setIndices(use);
            finder.extract(groups);
        }
    }

    const std::string name = fs::path(path).stem().string();
    std::ofstream out(outDir / (name + ".json"));
    out << "{\"scan\": \"" << name << "\", \"dots\": " << cloud->size() << ", \"bad_dots\": " << bad
        << ", \"floor_found\": " << (f.found ? "true" : "false");
    if (f.found)
        out << ", \"sensor_height\": " << f.d << ", \"floor_tilt_deg\": "
            << std::acos(std::min(1.0f, f.c)) * 180 / M_PI << ", \"floor_dots\": " << f.dots;
    out << ", \"objects\": [";
    for (size_t g = 0; g < groups.size(); ++g) {
        float lo[3] = {1e9f, 1e9f, 1e9f}, hi[3] = {-1e9f, -1e9f, -1e9f};
        for (int i : groups[g].indices) {
            label[i] = static_cast<int>(g);
            const auto& p = (*cloud)[i];
            const float v[3] = {p.x, p.y, p.z};
            for (int k = 0; k < 3; ++k) { lo[k] = std::min(lo[k], v[k]); hi[k] = std::max(hi[k], v[k]); }
        }
        out << (g ? ", " : "") << "{\"id\": " << g << ", \"dots\": " << groups[g].indices.size()
            << ", \"min\": [" << lo[0] << ", " << lo[1] << ", " << lo[2] << "], \"max\": ["
            << hi[0] << ", " << hi[1] << ", " << hi[2] << "]}";
    }
    out << "]}\n";
    std::ofstream ids(outDir / (name + ".ids"));
    for (int v : label) ids << v << '\n';
    out.close(); ids.close();
    if (!out || !ids) throw std::runtime_error("could not write results to " + outDir.string());
}

int main(int argc, char** argv) try {
    Settings s;
    int a = 1;
    for (; a + 1 < argc && std::string(argv[a]).rfind("--", 0) == 0; a += 2) {
        const std::string key = argv[a];
        const float v = std::stof(argv[a + 1]);
        if (key == "--range") s.range = v;
        else if (key == "--gap") s.gap = v;
        else if (key == "--min-dots") s.minDots = static_cast<int>(v);
        else if (key == "--floor") s.floorBand = v;
        else if (key == "--walls") s.removeWalls = v > 0;
        else if (key == "--wall-length") s.wallLength = v;
        else throw std::runtime_error("unknown setting " + key);
    }
    if (argc - a < 2) throw std::runtime_error("usage: real_detect [--gap m] <out folder> <scan.bin>...");
    const fs::path outDir = argv[a++];
    fs::create_directories(outDir);
    for (; a < argc; ++a) process(argv[a], outDir, s);
} catch (const std::exception& e) {
    std::cerr << "Error: " << e.what() << '\n';
    return 1;
}
