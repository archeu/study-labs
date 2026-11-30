#!/usr/bin/env bash
# 启动顺序实验：三种写法各跑 N 次，每次都是全新的库（down -v），记下应用连没连上、用了多久。
# 用法：./run.sh [次数，默认 3]      需要 docker compose；本机 docker 要 sudo 就设 DOCKER="sudo docker"
set -u
cd "$(dirname "$0")"
N=${1:-3}
DOCKER=${DOCKER:-docker}
printf '%-7s %-3s %-5s %-8s %s\n' 写法 第几次 退出码 耗时 应用看到的
for v in naive socket tcp; do
  for i in $(seq 1 "$N"); do
    p="j16race-$v"
    t0=$(date +%s.%N)
    $DOCKER compose -p "$p" -f "compose.$v.yaml" up --abort-on-container-exit --exit-code-from app > "/tmp/$p.log" 2>&1
    code=$?
    t1=$(date +%s.%N)
    seen=$(grep -E '^app-1' "/tmp/$p.log" | sed 's/^app-1 *| *//' | tr '\n' ' ' | cut -c1-90)
    printf '%-7s %-3s %-5s %-8s %s\n' "$v" "$i" "$code" "$(echo "$t1 - $t0" | bc | cut -c1-5)s" "$seen"
    $DOCKER compose -p "$p" -f "compose.$v.yaml" down -v > /dev/null 2>&1
    rm -f "/tmp/$p.log"
  done
done
