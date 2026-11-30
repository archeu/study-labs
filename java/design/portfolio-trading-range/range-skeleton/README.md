# 交易靶场 1.0

一个迷你交易系统（下单、券、库存、商品，五个服务），每个部件都埋过一颗真实的雷：可以一颗一颗触发，看监控怎么变，再照着排障记录把它排掉。

```text
$ make smoke
POST /orders  {"userId":1024,"skuId":88,"qty":2,"couponId":"MINUS20"}
201  {"orderId":9527,"payable":"778.00","status":"CREATED"}
```

## 30 分钟跑起来

要求：Docker（带 compose v2），空闲内存 6 GB 以上，能拉镜像。

```bash
git clone <仓库地址> trading-range && cd trading-range
cp .env.example .env
make up        # = docker compose up -d：只起核心 9 个服务，等全部 healthy
make smoke     # 下一单，期望看到 201 和订单号
make mine-hotkey && open http://localhost:3000   # 踩第一颗雷（要先 make up-obs）
```

第一次拉镜像最慢，网速一般时约 10 分钟。起不来先看 `make ps`：哪个服务不是 healthy，就看它的 `make logs s=<服务名>`。

## 档位：按内存开

| 档位 | 命令 | 加了什么 | 内存上限合计 |
|---|---|---|---|
| 核心 | `make up` | MySQL、Redis、Nacos、Seata、网关和四个业务服务 | 约 5.5 GB |
| 加消息 | `make up-mq` | Kafka、通知、积分 | 约 7.3 GB |
| 加搜索 | `make up-search` | Canal、Elasticsearch | 约 7.5 GB |
| 加观测 | `make up-obs` | Prometheus、Grafana、Jaeger | 约 6.8 GB |
| 全部 | `make up-all` | 以上全部 | 约 10.5 GB，要 16 GB 的机器 |

## 架构

四张图在 [docs/architecture.md](docs/architecture.md)：上下文、容器、部署、一次下单的时序。容量报告在 [docs/capacity-report.md](docs/capacity-report.md)，三条关键取舍的 ADR 在 [docs/adr/](docs/adr/)。

## 雷表

每颗雷一个开关、一条触发命令、一个该看的地方、一篇排障记录。默认全部关闭。

| 站 | 雷 | 触发 | 看哪里 | 排障记录 |
|---|---|---|---|---|
| J02 | 并发扣库存先查后减，超卖 | `make mine-oversell` | 订单数比库存多 | [synchronized、CAS 与原子类](https://study.ainiya.de/juc/synchronized-cas-atomic.html) |
| J03 | 只放不删的 static 集合，Full GC | `make mine-leak` | Grafana JVM 面板的老年代 | [JVM 故障排查](https://study.ainiya.de/jvm/jvm-troubleshooting.html) |
| J04 | 调库存的超时和重试没配对 | `make mine-retry` | 库存服务收到的请求数 | [HTTP 客户端与超时](https://study.ainiya.de/network/http-client-pool-timeouts.html) |
| J06 | 订单表 3 条慢 SQL | `make mine-slowsql` | MySQL 慢日志 | [执行计划与 SQL 调优](https://study.ainiya.de/database/mysql-explain-tuning.html) |
| J07 | 88 号热 key 同时过期，击穿 | `make mine-hotkey` | 商品库 QPS | [缓存三大问题](https://study.ainiya.de/redis/cache-problems.html) |
| J08 | 消费者不去重，积分加两次 | `make mine-dup` | 积分流水 | [幂等消费与顺序消息](https://study.ainiya.de/kafka/kafka-idempotent-ordering.html) |
| J09 | TCC 的 Try 晚到，券被悬挂 | `make mine-tcc-hang` | 券状态停在“冻结” | [分布式事务](https://study.ainiya.de/arch/distributed-transactions.html) |
| J10 | 库存服务整个挂掉 | `make mine-inventory-down` | Sentinel 降级次数 | [限流、熔断、降级](https://study.ainiya.de/cloud/sentinel-circuit-breaker.html) |
| J11 | 按店铺查订单，广播 8 张表 | `make mine-broadcast` | ShardingSphere SQL 日志 | [跨片查询](https://study.ainiya.de/database/sharding-cross-shard-query.html) |
| J13 | 对账任务在事务里调渠道，连接池被占满 | `make mine-pool` | HikariCP 等连接数 | [故障复盘](https://study.ainiya.de/observability/postmortem-review.html) |
| J16 | 券库长事务，连锁拖垮下单 | `make mine-coupon-lock` | 不用券的下单成功率 | [一次完整的故障复盘](https://study.ainiya.de/observability/postmortem-full-loop.html) |

J12 的 Redis 主节点宕机、J14 的 `-Xmx1g` 被 OOMKilled 要在 K8s 版本里演练，见 [docs/k8s.md](docs/k8s.md)。

## 博客

每颗雷一篇，标题写现象和数字，文末附复现命令和对应的 tag。列表在 [docs/blog.md](docs/blog.md)。

## 许可证

MIT
