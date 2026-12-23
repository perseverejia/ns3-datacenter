/*
 * gen-workload.cc — 固定流量文件生成工具
 *
 * 功能:
 *   读取配置文件, 从拓扑文件解析各数据中心的主机与网卡带宽,
 *   按跨域/内部流量占比生成一份固定的流量文件（格式与查询流文件一致,
 *   可直接作为 QUERY_FLOW_FILE 加载）。
 *
 * 流量模型:
 *   - 只取前两个数据中心: DC0 = 发送方, DC1 = 接收方;
 *   - DC1 内等间隔选中 RECEIVER_NUM 台接收主机;
 *   - 发送方主机总数 SENDER_NUM 按跨域/内部占比拆分为两组, 各自等间隔选取:
 *       远端发送主机: 位于 DC0, 生成跨域流;
 *       本地发送主机: 位于 DC1 且排除接收主机, 生成内部流;
 *   - 每台接收主机在 LAST_TIME_MS 内收到的跨域流与内部流,
 *     分别恒定占其网卡带宽的 CROSS_PCT 与 INTRA_PCT;
 *   - 每条流大小由 CDF 随机采样, 每类累计的最后一条流截断到精确配额;
 *   - 每台发送主机同一时刻只发一条流(空闲才被选中), 发送方全忙时
 *     流起点顺延到最早空闲时刻（接收速率瞬时下降, 总量不变）。
 *
 * 输出格式（与查询流文件一致）:
 *   第 1 行: 流数量
 *   之后每行: src dst pg dport size startTime(秒)
 *
 * 编译（在 ns-3.39 目录下）:
 *   g++ -O2 -std=c++17 -o gen-workload \
 *       examples/CrossDC-Algos/gen-workload.cc examples/CrossDC-Algos/cdf.c
 */

#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <cmath>
#include <string>
#include <vector>
#include <map>
#include <set>
#include <queue>
#include <algorithm>
#include <fstream>
#include <iostream>
#include <iomanip>
#include <sstream>

#include "cdf.h"

// ==================== 配置 ====================

struct GenConfig {
    std::string topoFile;
    std::string cdfFile;
    std::string outFile;
    uint32_t senderNum = 4;
    uint32_t receiverNum = 2;
    double crossPct = 0.3;
    double intraPct = 0.3;
    double lastTimeMs = 100.0;
    uint32_t seed = 7;
};

static void Die(const std::string &msg) {
    std::cerr << "[GEN-WORKLOAD ERROR] " << msg << std::endl;
    exit(1);
}

static GenConfig ParseConfig(const std::string &path) {
    std::ifstream conf(path.c_str());
    if (!conf.is_open())
        Die("cannot open config file: " + path);

    GenConfig cfg;
    std::string key;
    while (conf >> key) {
        if (key.empty() || key[0] == '#') {   // 跳过注释行
            std::string dummy;
            std::getline(conf, dummy);
            continue;
        }
        if (key == "TOPOLOGY_FILE")            conf >> cfg.topoFile;
        else if (key == "CDF_FILE_NAME")       conf >> cfg.cdfFile;
        else if (key == "OUTPUT_FILE")         conf >> cfg.outFile;
        else if (key == "SENDER_NUM")          conf >> cfg.senderNum;
        else if (key == "RECEIVER_NUM")        conf >> cfg.receiverNum;
        else if (key == "CROSS_PCT")           conf >> cfg.crossPct;
        else if (key == "INTRA_PCT")           conf >> cfg.intraPct;
        else if (key == "LAST_TIME_MS")        conf >> cfg.lastTimeMs;
        else if (key == "SEED")                conf >> cfg.seed;
        else {                                  // 未识别的键: 忽略该行
            std::string dummy;
            std::getline(conf, dummy);
        }
    }
    conf.close();

    if (cfg.topoFile.empty()) Die("TOPOLOGY_FILE not set");
    if (cfg.cdfFile.empty())  Die("CDF_FILE_NAME not set");
    if (cfg.outFile.empty())  Die("OUTPUT_FILE not set");
    if (cfg.receiverNum == 0) Die("RECEIVER_NUM must be > 0");
    if (cfg.senderNum == 0)   Die("SENDER_NUM must be > 0");
    if (cfg.lastTimeMs <= 0)  Die("LAST_TIME_MS must be > 0");
    if (cfg.crossPct < 0 || cfg.intraPct < 0) Die("CROSS_PCT/INTRA_PCT must be >= 0");
    if (cfg.crossPct + cfg.intraPct > 1.0 + 1e-9)
        std::cerr << "[GEN-WORKLOAD WARN] CROSS_PCT + INTRA_PCT > 1, "
                  << "接收主机带宽会超载" << std::endl;
    return cfg;
}

// ==================== 拓扑解析 ====================

struct TopoInfo {
    uint32_t nodeNum = 0;
    std::set<uint32_t> switches;
    std::vector<uint32_t> hosts;                 // 排序后的主机列表
    std::map<uint32_t, uint64_t> hostBw;         // 主机 -> 网卡带宽 (bps)
    std::map<uint32_t, uint32_t> hostToDc;       // 主机 -> DC 编号
    std::map<uint32_t, uint32_t> swToDc;         // 交换机 -> DC 编号
    uint32_t dcCount = 0;
    std::set<uint32_t> dciSwitches;              // 长链路两端交换机
};

static TopoInfo ParseTopology(const std::string &path) {
    std::ifstream topof(path.c_str());
    if (!topof.is_open())
        Die("cannot open topology file: " + path);

    TopoInfo topo;
    uint32_t nodeNum, switchNum, tors, linkNum, longLinkCount;
    topof >> nodeNum >> switchNum >> tors >> linkNum >> longLinkCount;
    topo.nodeNum = nodeNum;

    // 第 2 行: 交换机 ID 列表
    for (uint32_t i = 0; i < switchNum; i++) {
        uint32_t sid;
        topof >> sid;
        topo.switches.insert(sid);
    }

    // 第 3 行: 长链路编号（链路按文件顺序从 0 编号）
    std::vector<uint32_t> longLinkIdx(longLinkCount);
    for (uint32_t i = 0; i < longLinkCount; i++)
        topof >> longLinkIdx[i];

    // 第 4 行起: 链路 src dst rate delay err
    std::vector<std::pair<uint32_t, uint32_t>> links(linkNum);
    for (uint32_t i = 0; i < linkNum; i++) {
        uint32_t s, d;
        std::string rate, delay;
        double err;
        topof >> s >> d >> rate >> delay >> err;
        uint64_t bw = (uint64_t)std::stod(rate);
        links[i] = {s, d};

        // 主机链路: 一端是主机, 记录主机网卡带宽
        bool sSw = topo.switches.count(s) > 0;
        bool dSw = topo.switches.count(d) > 0;
        if (!sSw && dSw && topo.hostBw.find(s) == topo.hostBw.end())
            topo.hostBw[s] = bw;
        if (sSw && !dSw && topo.hostBw.find(d) == topo.hostBw.end())
            topo.hostBw[d] = bw;
    }
    topof.close();

    // 长链路两端交换机 = DCI 交换机（跨 DC 边, BFS 时跳过）
    for (uint32_t idx : longLinkIdx) {
        if (idx >= links.size())
            Die("long link index out of range: " + std::to_string(idx));
        topo.dciSwitches.insert(links[idx].first);
        topo.dciSwitches.insert(links[idx].second);
    }

    // 主机列表
    for (uint32_t nid = 0; nid < nodeNum; nid++)
        if (topo.switches.count(nid) == 0)
            topo.hosts.push_back(nid);

    // BFS 交换机连通分量 => DC 划分（跳过连着 DCI 交换机的边; DCI 交换机自身不属于任何 DC）
    uint32_t dcId = 0;
    for (uint32_t sw : topo.switches) {          // set 有序, 从最小 ID 起
        if (topo.swToDc.count(sw)) continue;
        if (topo.dciSwitches.count(sw)) continue; // DCI 交换机不作 BFS 起点
        std::queue<uint32_t> q;
        q.push(sw);
        topo.swToDc[sw] = dcId;
        while (!q.empty()) {
            uint32_t cur = q.front(); q.pop();
            // 用边表扩展: 找与 cur 相连的交换机
            for (uint32_t i = 0; i < links.size(); i++) {
                uint32_t a = links[i].first, b = links[i].second;
                uint32_t nb = (a == cur) ? b : (b == cur) ? a : UINT32_MAX;
                if (nb == UINT32_MAX) continue;
                if (topo.switches.count(nb) == 0) continue;   // 只在交换机间
                if (topo.dciSwitches.count(nb) || topo.dciSwitches.count(cur))
                    continue;                                  // 跳过 DCI 相关边
                if (topo.swToDc.count(nb) == 0) {
                    topo.swToDc[nb] = dcId;
                    q.push(nb);
                }
            }
        }
        dcId++;
    }
    topo.dcCount = dcId;

    // 主机归属 DC: 其所连交换机的 DC（主机只连非 DCI 交换机）
    for (uint32_t h : topo.hosts) {
        for (uint32_t i = 0; i < links.size(); i++) {
            uint32_t a = links[i].first, b = links[i].second;
            if (a == h && topo.swToDc.count(b)) { topo.hostToDc[h] = topo.swToDc[b]; break; }
            if (b == h && topo.swToDc.count(a)) { topo.hostToDc[h] = topo.swToDc[a]; break; }
        }
        if (topo.hostToDc.find(h) == topo.hostToDc.end())
            Die("host has no DC: " + std::to_string(h));
    }

    if (topo.hostBw.size() != topo.hosts.size())
        Die("some hosts have no link bandwidth in topology");
    if (dcId < 2)
        Die("topology has fewer than 2 DCs (found " + std::to_string(dcId) + ")");
    return topo;
}

// ==================== 主机等间隔选取 ====================

// 从有序主机池中等间隔选取 num 台: 取下标 i * len / num
static std::vector<uint32_t> PickEvenly(const std::vector<uint32_t> &pool, uint32_t num) {
    std::vector<uint32_t> out;
    if (num == 0 || pool.empty()) return out;
    if (num > pool.size())
        Die("PickEvenly: requested " + std::to_string(num) +
            " hosts but pool only has " + std::to_string(pool.size()));
    for (uint32_t i = 0; i < num; i++)
        out.push_back(pool[(uint64_t)i * pool.size() / num]);
    return out;
}

// ==================== 发送方空闲挑选 ====================

struct Sender {
    uint32_t id = 0;
    uint64_t bw = 0;          // 发送主机网卡带宽 (bps)
    double busyUntil = 0.0;   // 当前发送任务结束时刻 (秒)
    uint32_t flowCnt = 0;     // 发出的流数（统计用）
    uint64_t bytesSent = 0;   // 发出的总字节（统计用）
};

struct ClassStats {
    uint64_t delayCnt = 0;    // 发送方全忙导致的顺延次数
    double maxDelayS = 0.0;   // 最大顺延时长 (秒)
    uint64_t overCnt = 0;     // 结束时刻超出持续时间的流数
    double latestEndS = 0.0;  // 最晚流结束时刻 (秒)
};

// 挑选一个空闲发送方: 优先在 preferStart 时刻空闲的主机中随机挑;
// 全忙则顺延到最早空闲时刻, 在该时刻空闲的主机中随机挑
static Sender *PickIdleSender(std::vector<Sender> &pool, double preferStart,
                              double &actualStart, ClassStats &st) {
    // preferStart 时刻的空闲集合
    std::vector<uint32_t> idleIdx;
    for (uint32_t i = 0; i < pool.size(); i++)
        if (pool[i].busyUntil <= preferStart + 1e-12)
            idleIdx.push_back(i);

    if (!idleIdx.empty()) {
        actualStart = preferStart;
        return &pool[idleIdx[rand() % idleIdx.size()]];
    }

    // 全忙: 找最早空闲时刻
    double earliest = pool[0].busyUntil;
    for (auto &s : pool)
        if (s.busyUntil < earliest) earliest = s.busyUntil;

    st.delayCnt++;
    double delay = earliest - preferStart;
    if (delay > st.maxDelayS) st.maxDelayS = delay;

    std::vector<uint32_t> availIdx;
    for (uint32_t i = 0; i < pool.size(); i++)
        if (pool[i].busyUntil <= earliest + 1e-12)
            availIdx.push_back(i);

    actualStart = earliest;
    return &pool[availIdx[rand() % availIdx.size()]];
}

// ==================== 流规格生成与发送方分配 ====================

struct GenFlow {
    uint32_t src, dst, dport;
    uint64_t size;
    double start;   // 秒
};

// 流规格: 接收恒定速率时间线上的一条流（尚未分配发送方）
struct FlowSpec {
    uint32_t recvHost;
    uint64_t size;
    double preferStart;   // 接收时间线起点 (秒)
    bool isCross;         // true=跨域流(远端池), false=内部流(本地池)
};

static uint32_t g_dport = 20031;   // 端口计数器, 每流递增

// 为接收主机 recvHost 生成一类流的规格（跨域或内部）
// 接收恒定速率调度: 第 i 条流的接收起点 = 累计字节×8 / (pct × 接收带宽)
// 最后一条流截断到精确配额; 此阶段不分配发送方
static void GenFlowSpecs(uint32_t recvHost, uint64_t recvBw, double pct,
                         uint64_t targetBytes, struct cdf_table *cdf,
                         bool isCross, std::vector<FlowSpec> &specs,
                         uint32_t &flowCnt, uint64_t &bytes) {
    if (pct <= 0 || targetBytes == 0) return;

    double rate = pct * (double)recvBw;   // bps, 接收侧恒定速率
    uint64_t acc = 0;

    while (acc < targetBytes) {
        // CDF 采样流大小（防御 0 值）
        double v = gen_random_cdf(cdf);
        uint64_t size = (uint64_t)v;
        uint32_t retry = 0;
        while (size == 0 && retry++ < 16)
            size = (uint64_t)gen_random_cdf(cdf);
        if (size == 0) size = 1;

        // 最后一条流截断到精确配额
        if (acc + size >= targetBytes)
            size = targetBytes - acc;
        acc += size;

        // 接收时间线起点（恒定速率铺满持续时间）
        // acc 为字节, rate 为 bps: 字节×8/速率 = 秒
        double preferStart = (double)(acc - size) * 8.0 / rate;
        specs.push_back({recvHost, size, preferStart, isCross});
        flowCnt++;
        bytes += size;
    }
}

// 将全部流规格按接收时间线全局排序后交错分配发送方。
// 统一排序可避免单台接收主机的流先生成而独占发送方时间线,
// 导致后续接收主机的流全部顺延堆积到尾部
static void AssignSenders(std::vector<FlowSpec> &specs,
                          std::vector<Sender> &remotePool,
                          std::vector<Sender> &localPool,
                          double lastTimeS,
                          std::vector<GenFlow> &flows,
                          ClassStats &crossAll, ClassStats &intraAll) {
    std::sort(specs.begin(), specs.end(),
              [](const FlowSpec &a, const FlowSpec &b) {
                  return a.preferStart < b.preferStart;
              });

    for (auto &s : specs) {
        ClassStats &st = s.isCross ? crossAll : intraAll;
        std::vector<Sender> &pool = s.isCross ? remotePool : localPool;

        double preferStart = s.preferStart;
        double actualStart = preferStart;
        Sender *sp = PickIdleSender(pool, preferStart, actualStart, st);
        double txDur = (double)s.size * 8.0 / (double)sp->bw;
        sp->busyUntil = actualStart + txDur;
        sp->flowCnt++;
        sp->bytesSent += s.size;

        flows.push_back({sp->id, s.recvHost, g_dport++, s.size, actualStart});

        double end = actualStart + txDur;
        if (end > lastTimeS + 1e-9) st.overCnt++;
        if (end > st.latestEndS) st.latestEndS = end;
    }
}

// ==================== 输出辅助 ====================

static std::string JoinIds(const std::vector<uint32_t> &ids) {
    std::ostringstream oss;
    for (size_t i = 0; i < ids.size(); i++) {
        if (i) oss << " ";
        oss << ids[i];
    }
    return oss.str();
}

static void PrintHostStats(const std::string &tag, const std::vector<Sender> &pool) {
    std::cout << "  [" << tag << "]" << std::endl;
    for (auto &s : pool) {
        std::cout << "    host " << s.id << " (" << s.bw / 1e9 << "G): "
                  << s.flowCnt << " flows, "
                  << std::fixed << std::setprecision(1)
                  << s.bytesSent / 1e6 << " MB" << std::endl;
    }
}

// ==================== main ====================

int main(int argc, char **argv) {
    std::string confPath = (argc > 1) ? argv[1]
        : "examples/CrossDC-Algos/config/workload/config-gen-workload.txt";
    GenConfig cfg = ParseConfig(confPath);
    srand(cfg.seed);

    // ---- 拓扑与主机 ----
    TopoInfo topo = ParseTopology(cfg.topoFile);
    std::vector<uint32_t> dc0Hosts, dc1Hosts;
    for (uint32_t h : topo.hosts) {
        uint32_t dc = topo.hostToDc[h];
        if (dc == 0) dc0Hosts.push_back(h);
        else if (dc == 1) dc1Hosts.push_back(h);
    }
    if (dc0Hosts.empty() || dc1Hosts.empty())
        Die("DC0 or DC1 has no host");

    std::cout << "==== GEN-WORKLOAD ====" << std::endl;
    std::cout << "拓扑: " << cfg.topoFile
              << " (节点 " << topo.nodeNum << ", 交换机 " << topo.switches.size()
              << ", DC " << topo.dcCount << " 个; 使用 DC0=发送方, DC1=接收方)"
              << std::endl;
    if (topo.dcCount > 2)
        std::cout << "  [提示] 拓扑存在其他 DC, 已忽略（只配置 DC0/DC1）" << std::endl;
    std::cout << "DC0 主机 " << dc0Hosts.size() << " 台: " << JoinIds(dc0Hosts) << std::endl;
    std::cout << "DC1 主机 " << dc1Hosts.size() << " 台: " << JoinIds(dc1Hosts) << std::endl;

    // ---- 接收主机: DC1 等间隔选取 ----
    if (cfg.receiverNum > dc1Hosts.size())
        Die("RECEIVER_NUM exceeds DC1 host count");
    std::vector<uint32_t> recvHosts = PickEvenly(dc1Hosts, cfg.receiverNum);
    std::set<uint32_t> recvSet(recvHosts.begin(), recvHosts.end());

    // ---- 发送方拆分: 按 cross:intra 占比计算远端/本地台数 ----
    uint32_t remoteNum = 0, localNum = 0;
    double pctSum = cfg.crossPct + cfg.intraPct;
    if (pctSum > 0) {
        remoteNum = (uint32_t)llround((double)cfg.senderNum * cfg.crossPct / pctSum);
        if (cfg.crossPct > 0 && remoteNum == 0) remoteNum = 1;
        if (cfg.intraPct > 0 && remoteNum >= cfg.senderNum) remoteNum = cfg.senderNum - 1;
        localNum = cfg.senderNum - remoteNum;
    } else {
        Die("CROSS_PCT and INTRA_PCT are both 0");
    }
    std::cout << "发送方拆分: 远端(跨域) " << remoteNum << " 台 + 本地(内部) "
              << localNum << " 台 = " << cfg.senderNum << " 台" << std::endl;

    if (remoteNum > dc0Hosts.size())
        Die("remote sender count exceeds DC0 host count");

    // 本地发送主机池: DC1 排除接收主机
    std::vector<uint32_t> dc1Avail;
    for (uint32_t h : dc1Hosts)
        if (recvSet.count(h) == 0) dc1Avail.push_back(h);
    if (localNum > dc1Avail.size())
        Die("local sender count exceeds DC1 non-receiver host count ("
            + std::to_string(dc1Avail.size()) + ")");

    std::vector<uint32_t> remoteHosts = PickEvenly(dc0Hosts, remoteNum);
    std::vector<uint32_t> localHosts  = PickEvenly(dc1Avail, localNum);
    std::cout << "接收主机 (DC1): " << JoinIds(recvHosts) << std::endl;
    std::cout << "远端发送主机 (DC0): " << JoinIds(remoteHosts) << std::endl;
    std::cout << "本地发送主机 (DC1, 排除接收方): " << JoinIds(localHosts) << std::endl;

    // 发送方池
    std::vector<Sender> remotePool, localPool;
    for (uint32_t h : remoteHosts) remotePool.push_back({h, topo.hostBw[h], 0.0, 0, 0});
    for (uint32_t h : localHosts)  localPool.push_back({h, topo.hostBw[h], 0.0, 0, 0});

    // ---- CDF ----
    struct cdf_table cdfTable;
    init_cdf(&cdfTable);
    load_cdf(&cdfTable, cfg.cdfFile.c_str());
    double avgFlow = avg_cdf(&cdfTable);
    std::cout << "CDF: " << cfg.cdfFile << " (avg = " << std::fixed
              << std::setprecision(1) << avgFlow << " B)" << std::endl;

    // ---- 阶段 1: 逐接收主机铺接收时间线, 生成流规格 ----
    double T = cfg.lastTimeMs / 1000.0;
    std::vector<GenFlow> flows;
    std::vector<FlowSpec> specs;
    ClassStats crossAll, intraAll;
    uint32_t crossCnt = 0, intraCnt = 0;
    uint64_t crossBytes = 0, intraBytes = 0;
    uint64_t crossTargetTotal = 0, intraTargetTotal = 0;
    std::cout << "---- 逐接收主机铺接收时间线 ----" << std::endl;

    for (uint32_t r : recvHosts) {
        uint64_t bwR = topo.hostBw[r];
        uint64_t crossTarget = (uint64_t)((double)cfg.crossPct * bwR * T / 8.0);
        uint64_t intraTarget = (uint64_t)((double)cfg.intraPct * bwR * T / 8.0);
        crossTargetTotal += crossTarget;
        intraTargetTotal += intraTarget;

        uint32_t cc = 0, ic = 0;
        uint64_t cb = 0, ib = 0;
        GenFlowSpecs(r, bwR, cfg.crossPct, crossTarget, &cdfTable,
                     true, specs, cc, cb);
        GenFlowSpecs(r, bwR, cfg.intraPct, intraTarget, &cdfTable,
                     false, specs, ic, ib);
        crossCnt += cc;  intraCnt += ic;
        crossBytes += cb;  intraBytes += ib;

        std::cout << "  接收主机 " << r << " (" << bwR / 1e9 << "G): "
                  << "跨域 " << cc << " 条 / "
                  << std::fixed << std::setprecision(1)
                  << cb / 1e6 << "MB (目标 " << crossTarget / 1e6 << "MB)"
                  << ", 内部 " << ic << " 条 / "
                  << ib / 1e6 << "MB (目标 " << intraTarget / 1e6 << "MB)"
                  << std::endl;
    }

    // ---- 阶段 2: 全局按时间线排序, 交错分配发送方 ----
    AssignSenders(specs, remotePool, localPool, T, flows, crossAll, intraAll);

    // ---- 排序并写文件 ----
    std::sort(flows.begin(), flows.end(),
              [](const GenFlow &a, const GenFlow &b) { return a.start < b.start; });

    std::ofstream out(cfg.outFile.c_str());
    if (!out.is_open())
        Die("cannot open output file: " + cfg.outFile);
    out << flows.size() << "\n";
    for (auto &f : flows) {
        out << f.src << " " << f.dst << " 3 " << f.dport << " "
            << f.size << " " << std::fixed << std::setprecision(6) << f.start << "\n";
    }
    out.close();

    // ---- 控制台总结 ----
    std::cout << "==== 生成总结 ====" << std::endl;
    std::cout << "总流数: " << flows.size()
              << " (跨域 " << crossCnt << " 条, 内部 " << intraCnt << " 条)"
              << std::endl;
    std::cout << std::fixed << std::setprecision(1);
    std::cout << "跨域流量: " << crossBytes / 1e6 << " MB / 目标 "
              << crossTargetTotal / 1e6 << " MB ("
              << std::setprecision(2)
              << (crossTargetTotal ? 100.0 * crossBytes / (double)crossTargetTotal : 0.0)
              << "%)" << std::endl;
    std::cout << std::fixed << std::setprecision(1);
    std::cout << "内部流量: " << intraBytes / 1e6 << " MB / 目标 "
              << intraTargetTotal / 1e6 << " MB ("
              << std::setprecision(2)
              << (intraTargetTotal ? 100.0 * intraBytes / (double)intraTargetTotal : 0.0)
              << "%)" << std::endl;

    bool anyDelay = (crossAll.delayCnt + intraAll.delayCnt) > 0;
    std::cout << "顺延情况: " << (anyDelay ? "遇到顺延" : "未遇到顺延") << std::endl;
    if (anyDelay) {
        std::cout << std::fixed << std::setprecision(1);
        std::cout << "  跨域顺延 " << crossAll.delayCnt << " 次 (最大 "
                  << crossAll.maxDelayS * 1e3 << " ms)"
                  << ", 内部顺延 " << intraAll.delayCnt << " 次 (最大 "
                  << intraAll.maxDelayS * 1e3 << " ms)" << std::endl;
        uint64_t overAll = crossAll.overCnt + intraAll.overCnt;
        double latest = std::max(crossAll.latestEndS, intraAll.latestEndS);
        if (overAll > 0) {
            std::cout << "  [注意] " << overAll << " 条流因顺延超出持续时间窗口"
                      << ", 最晚流结束于 " << std::fixed << std::setprecision(3)
                      << latest * 1e3 << " ms (窗口 " << cfg.lastTimeMs << " ms)"
                      << std::endl;
        } else {
            std::cout << "  顺延未造成流量超出持续时间窗口" << std::endl;
        }
    }

    if (!remotePool.empty()) PrintHostStats("远端发送主机负载分布 (DC0)", remotePool);
    if (!localPool.empty())  PrintHostStats("本地发送主机负载分布 (DC1)", localPool);

    std::cout << "输出文件: " << cfg.outFile
              << " (第 1 行为流数量, 之后每行: src dst pg dport size startTime秒)"
              << std::endl;
    std::cout << "随机种子: " << cfg.seed << " (同种子复现同一文件)" << std::endl;

    free_cdf(&cdfTable);
    return 0;
}
