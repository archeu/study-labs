# 交易靶场答辩：追问题库

每道题一行。层：1 = 为什么（约束和选择），2 = 代价和证据（出过什么事、数字），3 = 换条件、极端情况（推演）。
证据写学习笔记的页面路径；写“推演”的，说明还没有实验或页面撑腰，答的时候要讲清“没测过，我会这样测”。
`QuestionBank` 会检查：每个主题三层都有题，每道题都有提纲和证据。

| id | 主题 | 层 | 追问 | 提纲 | 证据 |
|---|---|---|---|---|---|
| A1 | TCC 还是消息 | 1 | 券和库存为什么用 TCC，不用本地消息表？ | 下单那一刻就要确定应付金额和库存，用户在等；消息是最终一致，可能先告诉用户成功、再发现券已被用。 | arch/distributed-transactions.html |
| A2 | TCC 还是消息 | 2 | TCC 的代价是什么？出过什么问题？ | 每个分支三个方法加 fence 表；J09 演练过空回滚和悬挂；Seata TC 是新依赖；全局提交多一跳。 | java/pano-j09-order-across-three-dbs.html |
| A3 | TCC 还是消息 | 3 | Seata TC 整个挂了，下单会怎样？ | 开不了全局事务，下单失败。TC 是 3 节点 Raft，挂 1 个还能用；全挂时要么拒单，要么降级成“先下单、后核销券”，这要业务点头。 | arch/raft-consensus.html |
| A4 | TCC 还是消息 | 1 | 通知和积分为什么不也用 TCC？ | 不需要当场确定，用户不等；放进同步链路会让下单的可用率再乘上它们的可用率。 | arch/three-highs-map.html |
| B1 | 分片键 | 1 | 分片键为什么是 user_id？ | 最多的查询是“我的订单”；写入按用户散得开；1024 % 8 = 0，他的订单都在 ds_0.t_order_0。 | database/sharding-shardingsphere.html |
| B2 | 分片键 | 2 | 商家按店铺查订单怎么办？ | 不带分片键会广播 8 张表、内存里归并分页（J11 埋过）；所以商家查询走 ES，代价是秒级延迟。 | database/sharding-cross-shard-query.html |
| B3 | 分片键 | 3 | 一个大客户的订单特别多，压在一个分片上怎么办？ | 先用数据确认有没有这种热点；有的话，把大客户单独路由到专门的表，或者给分片键加一段随机后缀再分。 | 推演 |
| B4 | 分片键 | 3 | 订单量涨 10 倍，8 张表还够吗？ | 看容量报告：主库那一站换算约 1517 单/秒；不够就扩到 16 张，要做一次不停机迁移，或者换原生分布式库。 | database/online-data-migration.html |
| C1 | 同步还是异步 | 1 | 用户等的是哪几步？为什么这样划？ | 只等钱和货确定：网关到落库，估算二三十毫秒；通知、积分、搜索都在提交以后异步做。 | java/pano-j16-range-full-loop.html |
| C2 | 同步还是异步 | 2 | 异步带来了什么问题？ | 读侧有延迟：刚下单搜不到、从库读到旧状态；消息会重复，积分加过两次，所以消费者按 eventId 去重。 | kafka/kafka-idempotent-ordering.html |
| C3 | 同步还是异步 | 3 | Kafka 挂了 10 分钟，还能下单吗？ | 能。outbox 和订单在同一个本地事务里，消息留在表里等重发；通知晚到 10 分钟；告警看 outbox 积压行数。 | java/pano-j16-range-full-loop.html |
| C4 | 同步还是异步 | 1 | 为什么写 outbox，不在事务里直接发 Kafka？ | 直接发是双写：订单写成功、消息没发出去，或者反过来；Kafka 不可用时还会拖垮下单。 | arch/distributed-transactions.html |
| D1 | 一次故障 | 2 | 讲一次你处理过的故障。 | 券库长事务，券服务变慢，经订单服务线程池拖垮不用券的单，影响 20 分钟；根因一个诱因、两个放大器、发现慢；重放验证 8.7% 到 100%。 | observability/postmortem-full-loop.html |
| D2 | 一次故障 | 2 | 为什么只改超时不够？ | Little 定律：每秒 90 个用券单乘 0.3 秒约 27 个线程，比池子的 20 个多；重放实测不用券的单只成功 71%。 | observability/postmortem-full-loop.html |
| D3 | 一次故障 | 3 | 如果券服务不是变慢，而是直接挂了呢？ | 连接被拒，毫秒级失败，线程不被占住，不会扩散；慢比挂更可怕。 | observability/postmortem-full-loop.html |
| D4 | 一次故障 | 1 | 你怎么判断一个改进项真的有效？ | 同一个诱因、同样的量重放，按事先写好的标准；之后 30 天、90 天看 MTTD、MTTR 和同类复发。 | observability/postmortem-full-loop.html |
| E1 | 容量 | 2 | 系统每秒能下多少单？瓶颈在哪？ | 按示例输入和 65% 水位约 591 单/秒，瓶颈是商品服务，因为每单背后还有 10 次浏览；要说明这是模型加示例输入，不是生产实测。 | design/system-diagram-capacity-report.html |
| E2 | 容量 | 3 | 爆款来了怎么办？ | 一行库存加机器没用，链路掉到 195；按 skuId 限流每秒 97 单，再换扣法：Redis 预扣或库存分桶。 | design/system-diagram-capacity-report.html |
| E3 | 容量 | 1 | 网关的限流阈值怎么定的？ | 取容量报告里能加机器的站的最小值，向下取整；副本数变了要一起改。 | design/system-diagram-capacity-report.html |
| F1 | 选型和演进 | 1 | 为什么拆成微服务，不用单体？ | 靶场是为了练服务治理才拆的；真实业务按 J15 的结论，先做模块化单体、把边界守住，到了团队和部署节奏真的冲突时再拆。 | design/arch-evolution-modular-monolith.html |
| F2 | 选型和演进 | 1 | 为什么用 Kafka，不用 RocketMQ？ | 订单事件要能回放、多个消费组各读各的；RocketMQ 的事务消息和延迟消息更顺手，靶场的关单就只能定时扫表。 | kafka/mq-selection.html |
| F3 | 选型和演进 | 2 | 你写过的 ADR 里，哪一条后来证明错了？ | 拿一条真的来讲：当时的约束、后来变了什么、怎么改的；没有就说哪一条最可能错、什么信号出现时会重开。 | design/tech-selection-adr.html |
| F4 | 选型和演进 | 3 | 这个系统现在最大的问题是什么？ | 照实说：整套还没在一台机器上完整拉起来过；容量数字多是示例输入；Seata TC 是关键依赖。再说下一步怎么补。 | 推演 |
