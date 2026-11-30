# 交易靶场的入口命令。README 里的每条命令都在这里。
DC = docker compose

up:        ; $(DC) up -d --wait
up-mq:     ; $(DC) --profile mq up -d --wait
up-search: ; $(DC) --profile search up -d --wait
up-obs:    ; $(DC) --profile obs up -d --wait
up-all:    ; $(DC) --profile mq --profile search --profile obs up -d --wait
ps:        ; $(DC) ps
logs:      ; $(DC) logs --tail=200 $(s)
down:      ; $(DC) --profile mq --profile search --profile obs down -v

# 冒烟：用户 1024 买 2 件 88 号，用券 MINUS20，期望 201
smoke:
	curl -fsS -X POST localhost:8000/orders -H "Content-Type: application/json" \
	  -H "Idempotency-Key: smoke-$$(date +%s)" \
	  -d '{"userId":1024,"skuId":88,"qty":2,"couponId":"MINUS20"}'

# 雷的开关：打开一个配置项，对应服务热加载（这里只写了两颗，其余照着写）
mine-hotkey:      ; curl -fsS -X POST localhost:8000/admin/mines/hotkey/on
mine-coupon-lock: ; curl -fsS -X POST localhost:8000/admin/mines/coupon-lock/on
mines-off:        ; curl -fsS -X POST localhost:8000/admin/mines/all/off

.PHONY: up up-mq up-search up-obs up-all ps logs down smoke mine-hotkey mine-coupon-lock mines-off
