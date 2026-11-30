# 交易靶场：系统全景图

四张图，每张只回答一个问题。GitHub 会直接渲染下面的 Mermaid 代码块；改架构时改这里，评审时看 diff。

| 图 | 回答的问题 | 给谁看 |
|---|---|---|
| 1 上下文图 | 系统给谁用、依赖哪些外部系统 | 所有人，第一次看的人 |
| 2 容器图 | 由哪些能单独部署的块组成，谁调谁，同步还是异步 | 开发、评审 |
| 3 部署图 | 跑在哪、每样几份、坏一份会怎样 | 运维、值班、容量评估 |
| 4 动态图 | 一次下单按什么顺序走，用户等到哪一步 | 排障、答辩 |

“容器”是 C4 模型里的词，指一个能单独部署、单独运行的东西（一个服务、一个数据库），不是 Docker 容器。

## 1 上下文图：谁在用、依赖谁

```mermaid
flowchart LR
  buyer([买家 App])
  ops([运营后台])
  range[交易靶场<br/>下单、券、库存、商品]
  pay[(支付渠道)]
  push[(短信和推送)]
  buyer -- 下单、付款、查订单 --> range
  ops -- 改价、发券 --> range
  range -- 查单、退款 --> pay
  range -- 待付款、发货通知 --> push
```

## 2 容器图：由哪些块组成，谁调谁

实线是同步调用（用户在等），虚线是异步（用户不等）。

```mermaid
flowchart LR
  app([App]) -- HTTPS --> gw[gateway<br/>Spring Cloud Gateway + Sentinel]
  gw -- HTTP --> order[order-svc]
  order -- HTTP 查价 --> product[product-svc]
  order -- HTTP TCC Try --> coupon[coupon-svc]
  order -- HTTP TCC Try --> inv[inventory-svc]
  order -- JDBC 经 ShardingSphere --> odb[(订单库 ds_0 / ds_1)]
  product --> redis[(Redis)]
  product --> pdb[(商品库)]
  coupon --> cdb[(券库)]
  inv --> idb[(库存库)]
  order -- 开启、提交全局事务 --> tc[Seata TC]
  tc -- Confirm / Cancel --> coupon
  tc -- Confirm / Cancel --> inv
  odb -. outbox 投递 .-> kafka[[Kafka order-events]]
  kafka -.-> notify[notify-svc]
  kafka -.-> points[points-svc]
  odb -. binlog .-> canal[Canal] -.-> es[(Elasticsearch)]
```

## 3 部署图：跑在哪、几份

```mermaid
flowchart TB
  subgraph k8s[Kubernetes 集群 · namespace range]
    gw[gateway ×2]
    order[order-svc ×4]
    product[product-svc ×2]
    coupon[coupon-svc ×2]
    inv[inventory-svc ×2]
    notify[notify-svc ×1]
    points[points-svc ×2]
  end
  subgraph data[数据层]
    odb[(订单库 ds_0、ds_1<br/>各一主一从)]
    redis[(Redis 一主两从 + 3 哨兵)]
    kafka[[Kafka 3 broker]]
    es[(ES 1 节点)]
    tc[Seata TC 3 节点]
  end
  k8s --> data
```

## 4 动态图：一次下单按什么顺序走

用户 1024 买 2 件 88 号，用券 MINUS20，订单 9527。和学习笔记里的 J16 全景页是同一条链路。

```mermaid
sequenceDiagram
  autonumber
  participant A as App
  participant G as gateway
  participant O as order-svc
  participant P as product-svc
  participant C as coupon-svc
  participant I as inventory-svc
  participant D as 订单库 ds_0
  participant T as Seata TC
  A->>G: POST /orders（Idempotency-Key）
  G->>O: 验过 JWT、过限流
  O->>P: GET /products/88
  P-->>O: 399.00
  O->>C: Try 冻结 MINUS20
  O->>I: Try 冻结 2 件
  O->>D: 一个事务：t_order_0 + outbox
  O->>T: 全局提交
  T->>C: Confirm
  T->>I: Confirm
  O-->>A: 201，订单 9527
  Note over D: 之后异步：binlog 到 Canal 再到 ES，outbox 到 Kafka 再到消费者
```
