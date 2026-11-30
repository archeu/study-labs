# 别人 30 分钟能跑起来：作品集，靶场开源和技术博客

对应页面：[别人 30 分钟能跑起来：作品集，靶场开源和技术博客](https://study.ainiya.de/design/portfolio-trading-range.html)（Java 地图 J16 第 3 个知识点，全景第 12 站；AI 主线的对应页是 `agent/portfolio-open-source`）

## 里面有什么

| 目录或类 | 是什么 |
|---|---|
| `startup-race/` | 启动顺序实验：同一个数据库、同一个“启动时连一次库”的应用，三种写法（只写 `depends_on`、健康检查走 socket、健康检查走 TCP），`run.sh` 各跑 N 次 |
| `range-skeleton/` | 靶场仓库公开时的骨架：README（一句话、30 分钟路线、档位、雷表）、按 profile 分档的 `compose.yaml`、`.env.example`、`Makefile` |
| `PortfolioCheck` | 对骨架做体检：README 必备小节、雷表每行有触发命令和排障链接、每个服务有健康检查和内存上限、数据库健康检查走 TCP、`depends_on` 都等 healthy、镜像不用 latest、TODO 数、各档位内存合计 |

骨架里的业务服务镜像（`range/order-svc:1.0.0` 等）还不存在，`compose.yaml` 只用 `docker compose config` 校验过语法，没有整套拉起来过。

## 怎么跑

```bash
# 启动顺序实验（要 docker compose；本机 docker 要 sudo 就加 DOCKER="sudo docker"）
cd java/design/portfolio-trading-range/startup-race && ./run.sh 3

# 体检
cd java
mvn -q -pl design/portfolio-trading-range compile exec:java \
  -Dexec.mainClass=labs.design.portfolio_trading_range.PortfolioCheck   # 可加 -Dexec.args="--budget=12288"

# 校验骨架的 compose 写法
cd java/design/portfolio-trading-range/range-skeleton
docker compose --env-file .env.example --profile mq --profile search --profile obs config -q
```

## 预期输出

2026-12-01，2 核 ARM，Docker 27.3.1 + Compose 2.29.7，镜像 `pgvector/pgvector:pg17`（PostgreSQL 17.11）；体检用 OpenJDK 17.0.21。

启动顺序实验，每种 3 次：

| 写法 | 应用连上了吗 | 应用看到的 |
|---|---|---|
| naive：`depends_on: [db]` | 0 / 3 | `Connection refused` |
| socket：`pg_isready -U postgres` | 0 / 3 | `Connection refused` |
| tcp：`pg_isready -h 127.0.0.1 -U postgres` | 3 / 3 | `1000000` |

原因：镜像首次启动时先起一个只开 unix socket 的临时实例跑初始化脚本（这里灌 100 万行、建索引，约 7 秒），跑完关掉，再起正式实例开 TCP。走 socket 的健康检查在临时实例阶段就通过了。MySQL 官方镜像同理（临时实例带 `--skip-networking`），健康检查要写 `mysqladmin ping -h 127.0.0.1`。

体检：README 7 项全过；17 个服务都有健康检查和内存上限；还有 4 处 TODO；核心档 5632 MB 在 6 GB 预算内，加消息 7424、加搜索 7680、加观测 6912 都超，全部 10752 MB。

## 练习

1. 把 `initdb/01-seed.sql` 里的 100 万改成 1000，再跑 socket 那一组：还会 3 次全失败吗？（窗口变短，可能偶尔成功：这种“有时候行”的最难查）
2. 在 naive 那份里给 app 加 `restart: on-failure`：能不能起来？代价是什么？
3. 把体检的预算改成 12288（16 GB 机器），看哪几档变成 ✓。
4. 照着 `mine-hotkey` 的写法，给雷表里另一颗雷补上 Makefile 目标，再让体检多查一条：雷表里的每个 `make mine-xxx` 在 Makefile 里都存在。
