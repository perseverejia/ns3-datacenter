# NS-3 跨数据中心拥塞控制实验（CrossDC-Algos）

基于 NS-3.39 的跨数据中心（Cross-DC）拥塞控制算法对比实验项目。多个数据中心通过长 RTT 的 WAN 互联，域内（intra-DC）短 RTT 流与跨域（inter-DC）长 RTT 流混合竞争，对比各算法在 FCT、瓶颈队列、PFC、丢包等指标上的表现。

## 目录结构

```
ns3/
└── simulator/
    └── ns-3.39/                        # NS-3.39 主仿真器（编译与运行均在此目录）
        └── examples/CrossDC-Algos/     # 跨域拥塞控制实验目录（核心）
            ├── crossDC-evaluation-workload.cc   # workload 仿真主程序
            ├── scripts/
            │   ├── run_single_workload_algo.py  # 单算法运行脚本（现行版）
            │   └── run_all_algos.sh             # 批量运行脚本（8 种算法）
            ├── plot_evaluation.py               # 评估画图脚本（full/txrate/perflow 三种模式）
            ├── config/
            │   ├── workload/config-workload.txt # 主配置（拓扑/负载/算法参数）
            │   ├── topology/                    # 拓扑文件（topology.txt / topology-multiDC.txt）
            │   ├── query-flow/                  # query 流场景文件
            │   └── flows/                       # 背景流文件
            └── results/
                ├── dump/                # 仿真日志（原始 dump）
                ├── evaluation/          # 评估 PDF 输出
                ├── fct/ pfc/ txrate/    # FCT / PFC / 发送速率数据
                └── big-simulator/       # 各实验备份（analysis 等）
```

## 支持的算法

| ccMode | 算法    | 说明 |
|--------|---------|------|
| 1      | DCQCN   | 标准 DCQCN |
| 3      | HPCC    | 基于 INT 遥测 |
| 7      | TIMELY  | 基于时间戳 RTT |
| 10     | DCTCP   | DCTCP |
| 12     | Bifrost | DCI 交换机周期 PFC |
| 13     | FRP     | 交换机周期反馈 |
| 14     | ROCC    | FRP 变体 |
| 15     | ATC     | 网关模式（基于 DCQCN） |
| 16     | DCIEXT  | 接收方 DCI 交换机周期探测可用带宽（RTT 驱动，0xFA 反馈限速） |
| 17     | EPFC    | 接收方 excess 带宽反馈（CCF 设速 + 端口门控） |
| 18     | GRC     | DCI 网侧速率控制，端侧复用现有 DCQCN |
| 19     | THEMIS  | PNP/TRP 循环资源控制（圈内转圈转发 + 水位滞回放行），端侧复用现有 DCQCN |

## 运行路径

所有运行均在 `simulator/ns-3.39` 目录下进行。

### 1. 编译

```bash
cd simulator/ns-3.39
./ns3 build
```

### 2. 运行单个算法

```bash
cd simulator/ns-3.39

# 基本用法: python3 examples/CrossDC-Algos/scripts/run_single_workload_algo.py <ccMode> <ALGO>
python3 examples/CrossDC-Algos/scripts/run_single_workload_algo.py 16 DCIEXT

# 指定 query 流场景 + 轻量模式（常用）
python3 examples/CrossDC-Algos/scripts/run_single_workload_algo.py 16 DCIEXT --light \
    --query-flow examples/CrossDC-Algos/config/query-flow/eval_3c2i.txt --timeout 600
```

### 3. 批量运行

```bash
cd simulator/ns-3.39

# 全部算法（DCQCN/HPCC/Timely/FRP/ROCC/Bifrost/GRC/THEMIS）
bash examples/CrossDC-Algos/scripts/run_all_algos.sh

# 指定算法
bash examples/CrossDC-Algos/scripts/run_all_algos.sh "1:DCQCN" "18:GRC"
```

### 4. 评估画图（plot_evaluation.py）

```bash
cd simulator/ns-3.39/examples/CrossDC-Algos

# perflow 模式：每流独立颜色的 TX Rate 对比图（时间轴自适应到流结束）
python3 plot_evaluation.py --mode perflow --log eval_3c2i.log --out-name 3C2I \
    --query-flow config/query-flow/eval_3c2i.txt

# full 模式：吞吐量 + 瓶颈队列双子图
python3 plot_evaluation.py --mode full --log algo_cc16_load0pct.log --out-name DCIEXT

# txrate 模式：单面板 TX Rate
python3 plot_evaluation.py --mode txrate --log algo_cc16_load0pct.log --out-name dciext
```

输出保存到 `results/evaluation/{out-name}.pdf`。

## 拓扑与流量设置

拓扑、流量、网关部署、队列监控全部集中在 `config/workload/config-workload.txt`，切换实验无需改代码。

### 两种实验模式

| | small-multiDC（小场景测试） | big-2DC（大规模仿真） |
|---|---|---|
| 拓扑文件 | `config/topology/topology-multiDC.txt` | `config/topology/topology-2DC.txt` |
| 规模 | 3 DC × 4 主机 + 12 台交换机（SW12–SW23） | 2 DC × 256 主机 + 42 台交换机 |
| WAN | SW21↔SW22↔SW23 两条 100G/5ms | SW276↔SW553 一条 100G/5ms |
| 发送侧网关（节点个数 + ID） | 2 台：21、23 | 1 台：276 |
| 接收侧网关（节点个数 + ID） | 1 台：22 | 1 台：553 |
| DCIEXT 发送方列表 | 2 台：21、23 | 1 台：276 |
| EPFC 接收方 DCI | 1 台：22 | 1 台：553 |
| Bifrost 部署交换机 | 21（DC_C 方向则改 23） | 276 |
| 队列监控列表 | 12–23 全部 12 台 | 256–276、533–553 共 42 台 |



### 流量设置

- **配置流**（自己在场景文件中指定的流）：`QUERY_FLOW_FILE` 指定场景文件，格式为首行流数，每行 `src dst pg dport size startTime`（size 单位字节，startTime 单位秒，相对 `START_TIME` 偏移）；`--query-flow` 参数可在运行时覆盖。
- **负载生成流**（根据负载自动生成的流）：按 `CDF_FILE_NAME`（默认 Alistorage.txt）的流尺寸分布自动生成，负载比例由 `LOAD` / `LOAD_DC1`（各 DC 独立）控制，`0` 表示不生成；`FLOW_LAUNCH_END_TIME` 为生成时间窗口。
- **时间控制**：`START_TIME` 配置流起始时刻；`SIMULATOR_STOP_TIME` 仿真总时长（秒）；`QUERY_AUTO_STOP 1` 时全部配置流完成即提前结束。

## CrossDC 实现的功能


### 评估指标与监控

- **FCT 统计**：跨域 / 域内 query 流的 avg、P99、完成数，混合 avg（前 800 域内 + 全部跨域）
- **瓶颈队列**：自动检测平均队列长度最大的交换机端口，输出 avg / max 队列长度
- **PFC 统计**：每端口 PAUSE / RESUME 触发次数
- **丢包统计**：交换机 MMU 准入失败计数，仿真结束打印 `[DROP_STATS] node=... drop_packets=... drop_bytes=...`
- **TX Rate**：逐流发送速率采样，用于收敛性分析（公平份额 = 40Gbps / 流数）

### 结果文件命名

- 日志：`results/dump/algo_cc{ccMode}_load{load}.log`
- FCT：`results/fct/fct_{algo}_alistorage_load{load}.txt`
- 评估图：`results/evaluation/{out-name}.pdf`
