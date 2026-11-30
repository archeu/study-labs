# 一张图、一张表：系统全景图和容量报告

对应页面：[一张图、一张表：系统全景图和容量报告](https://study.ainiya.de/design/system-diagram-capacity-report.html)（Java 地图 J16 第 1 个知识点，全景第 1、5 站）

## 里面有什么

| 文件 | 是什么 |
|---|---|
| `docs/architecture.md` | 交易靶场的四张图：上下文、容器、部署、一次下单的时序。Mermaid 写的，GitHub 直接渲染 |
| `stops.csv` | 容量报告的输入：一单经过的每一站，单实例拐点、实例数、每单调用几次、怎么扩容、数字从哪来 |
| `CapacityModel.java` | 读 `stops.csv`，把每站换算成“每秒多少单”，找瓶颈，给限流阈值，单列热点行和异步站 |
| `docs/capacity-report.md` | `--write` 生成的容量报告 |

公式：

```
容量（单/秒）= 单实例拐点 × 实例数 × 安全水位 ÷ 每单调用次数
峰值利用率   = 目标峰值 × 每单调用次数 ÷（单实例拐点 × 实例数）
```

## 怎么跑

```bash
cd java
mvn -q -pl design/system-diagram-capacity-report compile exec:java \
  -Dexec.mainClass=labs.design.system_diagram_capacity_report.CapacityModel \
  -Dexec.args="--hot=0.5"
```

参数都可省：`--peak=500`（目标峰值，单/秒）、`--browse=10`（每单伴随的浏览请求）、`--hit=0.98`（商品缓存命中率）、`--coupon=0.6`（用券比例）、`--hot=0.05`（最热 SKU 占订单的比例）、`--water=0.65`（安全水位）、`--peakMinutes=10`；加 `--write` 写出 `docs/capacity-report.md`。

## 预期输出

2026-12-01，2 核 ARM，OpenJDK 17.0.21（代码按 `--release 8` 编译）。`stops.csv` 里的拐点大多是示例量级，不是同一次压测的结果；热点行的 300 次/秒取自 J06 热点行那页的本机实测。

| 场景 | 参数 | 同步链路容量 | 瓶颈 |
|---|---|---:|---|
| 平时 | 默认 | 591 单/秒 | 商品 product-svc（被每单 10 次浏览吃掉） |
| 爆款 | `--hot=0.5` | 195 单/秒 | 最热 SKU 那一行，加机器没用；按 skuId 限流每秒 97 单 |
| 缓存大面积失效 | `--hit=0.5` | 355 单/秒 | 商品库 |
| 目标翻倍 | `--peak=1000` | 591 单/秒 | 4 个站低于目标：product 591、gateway 709、order 780、inventory 780 |
| 异步积压 | `--peak=2500 --hot=0.01` | — | Canal 到 ES 每秒多进 500 条，10 分钟后积压 30 万条，约 3 分钟追平 |

## 练习

先猜结果，再运行。

1. 把 `browse` 从 10 改成 20：瓶颈还是 product-svc 吗？容量变成多少？
2. 把 order-svc 的实例数从 4 改成 2：哪一站变成瓶颈？网关阈值跟着变成多少？
3. 在 `stops.csv` 里加一站“支付渠道查单接口”，渠道给的限额是 200 次/秒、每单调 1 次、扩容方式写“找渠道谈”：它会不会成为瓶颈？
4. 爆款场景下，把最热 SKU 那一行的扣法换成 Redis 预扣（拐点改成 50000、扩容方式改成“加分片”）：瓶颈换到哪？
5. 给 `docs/architecture.md` 的容器图加上支付渠道和短信，箭头写清协议和同步、异步。
