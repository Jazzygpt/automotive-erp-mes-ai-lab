// Rack simulator: fires virtual laser beams at a line-side rack.
// Writes scan.pcd (what the sensor sees) and truth.json (the answer key).
// Units: metres. x = along the rack, y = depth into the rack, z = height.
#include <algorithm>
#include <cmath>
#include <fstream>
#include <iostream>
#include <random>
#include <stdexcept>
#include <string>
#include <vector>

struct Vec3 { double x, y, z; };

struct Box {            // axis-aligned box: every object in the scene is one
    Vec3 lo, hi;
};

struct Slot {
    std::string id;
    bool occupied;
    double fill;        // carton height / slot height, 0 to 1
    int beams = 0;      // beams aimed at this slot...
    int blocked = 0;    // ...and how many were stopped before reaching the rack
};

// --- Rack layout -----------------------------------------------------------
constexpr int    kCols = 4, kRows = 3;
constexpr double kSlotW = 1.0, kSlotH = 0.8, kDepth = 0.8;
constexpr double kRackY = 2.0;       // rack front is 2 m from the sensor path
constexpr double kFirstShelf = 0.2;  // height of the lowest shelf
constexpr double kBeam = 0.05;       // thickness of posts and shelves
constexpr double kMaxRange = 12.0;
constexpr double kSensorZ = 1.4;     // sensor height

// Distance along the beam to the box, or -1 for a miss ("slab" method):
// find where the beam enters and leaves the box on each axis, then check
// that all three intervals overlap.
double hit(const Vec3& o, const Vec3& d, const Box& b) {
    const double O[3] = {o.x, o.y, o.z}, D[3] = {d.x, d.y, d.z};
    const double L[3] = {b.lo.x, b.lo.y, b.lo.z}, H[3] = {b.hi.x, b.hi.y, b.hi.z};
    double enter = 0.0, leave = kMaxRange;
    for (int i = 0; i < 3; ++i) {
        if (std::abs(D[i]) < 1e-12) {               // beam parallel to this side
            if (O[i] < L[i] || O[i] > H[i]) return -1;
            continue;
        }
        double t1 = (L[i] - O[i]) / D[i], t2 = (H[i] - O[i]) / D[i];
        if (t1 > t2) std::swap(t1, t2);
        enter = std::max(enter, t1);
        leave = std::min(leave, t2);
        if (enter > leave) return -1;
    }
    return enter > 0 ? enter : -1;
}

int main(int argc, char** argv) try {
    const unsigned seed  = argc > 1 ? std::stoul(argv[1]) : 1;
    const double   noise = argc > 2 ? std::stod(argv[2]) : 0.01;  // std dev, metres
    const int blockers = argc > 3 ? std::stoi(argv[3]) : 0;       // objects in the aisle
    if (blockers < 0) throw std::invalid_argument("blockers must be >= 0");
    if (noise < 0) throw std::invalid_argument("noise must be >= 0");
    std::mt19937 rng(seed);                       // same seed = same scene
    std::uniform_real_distribution<double> uni(0.0, 1.0);
    std::normal_distribution<double> gauss(0.0, 1.0);

    // 1. Build the scene: floor, back wall, posts, shelves, cartons
    const double rackW = kCols * kSlotW, rackTop = kFirstShelf + kRows * kSlotH;
    std::vector<Box> scene = {
        {{-3, -1, -0.1}, {rackW + 3, 5, 0}},
        {{-3, 4, 0}, {rackW + 3, 4.1, 4}},
    };
    for (int c = 0; c <= kCols; ++c)
        for (double y : {kRackY, kRackY + kDepth - kBeam})
            scene.push_back({{c * kSlotW - kBeam / 2, y, 0},
                             {c * kSlotW + kBeam / 2, y + kBeam, rackTop}});
    for (int r = 0; r <= kRows; ++r) {
        const double z = kFirstShelf + r * kSlotH;
        scene.push_back({{0, kRackY, z - kBeam}, {rackW, kRackY + kDepth, z}});
    }

    std::vector<Slot> slots;
    for (int r = 0; r < kRows; ++r)
        for (int c = 0; c < kCols; ++c) {
            Slot s{"R" + std::to_string(r + 1) + "C" + std::to_string(c + 1),
                   uni(rng) < 0.6, 0.0};
            if (s.occupied) {
                s.fill = 0.25 + 0.6 * uni(rng);
                const double x = c * kSlotW, z = kFirstShelf + r * kSlotH;
                scene.push_back({{x + 0.1, kRackY + 0.1, z},
                                 {x + kSlotW - 0.1, kRackY + kDepth - 0.1, z + s.fill * kSlotH}});
            }
            slots.push_back(s);
        }

    // Things standing in the aisle (a person, a trolley, a stack of boxes)
    const size_t firstBlocker = scene.size();
    for (int i = 0; i < blockers; ++i) {
        const double w = 0.4 + 0.8 * uni(rng), h = 0.8 + 1.2 * uni(rng);
        const double x = uni(rng) * (rackW - w), y = 1.0 + 0.4 * uni(rng);
        scene.push_back({{x, y, 0}, {x + w, y + 0.4, h}});
    }

    // 2. Scan: sensor slides past the rack, firing a vertical fan at each stop
    std::vector<Vec3> cloud;
    for (double sx = 0; sx <= rackW + 1e-9; sx += 0.02) {
        const Vec3 origin{sx, 0, kSensorZ};
        for (double deg = -45; deg <= 45; deg += 0.5) {
            const double a = deg * std::acos(-1.0) / 180;
            const Vec3 dir{0, std::cos(a), std::sin(a)};
            double best = kMaxRange;
            bool found = false;
            bool stoppedByBlocker = false;
            for (size_t i = 0; i < scene.size(); ++i) {   // nearest surface wins
                const double t = hit(origin, dir, scene[i]);
                if (t > 0 && t < best) {
                    best = t; found = true;
                    stoppedByBlocker = i >= firstBlocker;
                }
            }
            // Answer key: which slot was this beam aimed at, and did it get there?
            const double zAtRack = kSensorZ + std::tan(a) * kRackY;
            const int col = static_cast<int>(sx / kSlotW);
            const int row = static_cast<int>(std::floor((zAtRack - kFirstShelf) / kSlotH));
            if (col < kCols && row >= 0 && row < kRows) {
                Slot& s = slots[row * kCols + col];
                ++s.beams;
                if (stoppedByBlocker) ++s.blocked;
            }
            if (!found || uni(rng) < 0.02) continue;   // 2% lost returns
            best += noise * gauss(rng);
            cloud.push_back({origin.x, dir.y * best, origin.z + dir.z * best});
        }
    }

    // 3. Save the point cloud and the answer key
    std::ofstream pcd("scan.pcd");
    pcd << "# .PCD v0.7\nVERSION 0.7\nFIELDS x y z\nSIZE 4 4 4\nTYPE F F F\nCOUNT 1 1 1\n"
        << "WIDTH " << cloud.size() << "\nHEIGHT 1\nVIEWPOINT 0 0 0 1 0 0 0\nPOINTS "
        << cloud.size() << "\nDATA ascii\n";
    for (const Vec3& p : cloud) pcd << p.x << ' ' << p.y << ' ' << p.z << '\n';

    std::ofstream truth("truth.json");
    truth << "{\"simulated\": true, \"seed\": " << seed << ", \"noise_m\": " << noise
          << ", \"slots\": [\n";
    for (size_t i = 0; i < slots.size(); ++i)
        truth << "  {\"id\": \"" << slots[i].id << "\", \"occupied\": "
              << (slots[i].occupied ? "true" : "false") << ", \"fill\": " << slots[i].fill
              << ", \"blocked\": " << double(slots[i].blocked) / std::max(1, slots[i].beams)
              << (i + 1 < slots.size() ? "},\n" : "}\n");
    truth << "]}\n";
    pcd.close(); truth.close();
    if (!pcd || !truth) throw std::runtime_error("could not write output files");

    std::cout << cloud.size() << " points, " << slots.size() << " slots, seed " << seed << '\n';
} catch (const std::exception& e) {
    std::cerr << "Error: " << e.what() << "\nUsage: rack_sim [seed] [noise_metres] [blockers]\n";
    return 1;
}
