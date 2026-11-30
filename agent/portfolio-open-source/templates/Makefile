# make demo：回放模式，不需要 API key。把下面的命令换成你仓库里真实的启动方式。
MODE ?= replay

demo:
	docker compose up -d --wait
	uv run python -m oncall.demo --alert demo/alerts/order-04-p99.json --mode $(MODE)

eval:
	uv run python eval/run.py run --prompt @6 --name local
	uv run python eval/report.py > EVAL_REPORT.md

down:
	docker compose down -v

.PHONY: demo eval down
