#!/bin/bash

# 0 20 22 5 * nohup /bin/bash /root/anshentong/benchtest/test_plan.sh >> /root/anshentong/benchtest/test_plan.log 2>&1 &

WORK_DIR="/root/anshentong/benchtest"

cd "$WORK_DIR"

# 压测前ping 3次预热

# 1. 压测大模型
# 1.1 压测Qwen模型
./benchtester_linux_x86_64 ping --config examples/llm_template_qwen.toml
./benchtester_linux_x86_64 ping --config examples/llm_template_qwen.toml
./benchtester_linux_x86_64 ping --config examples/llm_template_qwen.toml
./benchtester_linux_x86_64 run --config examples/llm_template_qwen.toml

sleep 300

# 1.2 压测DeepSeek模型
./benchtester_linux_x86_64 ping --config examples/llm_template_ds.toml
./benchtester_linux_x86_64 ping --config examples/llm_template_ds.toml
./benchtester_linux_x86_64 ping --config examples/llm_template_ds.toml
./benchtester_linux_x86_64 run --config examples/llm_template_ds.toml

sleep 300

# 2. 压测业务接口
# 2.1 压测文书生成接口
./benchtester_linux_x86_64 ping --config examples/http_template_create.toml
./benchtester_linux_x86_64 ping --config examples/http_template_create.toml
./benchtester_linux_x86_64 ping --config examples/http_template_create.toml
./benchtester_linux_x86_64 run --config examples/http_template_create.toml

sleep 300

# 2.2 压测文书评查接口
./benchtester_linux_x86_64 ping --config examples/http_template_review.toml
./benchtester_linux_x86_64 ping --config examples/http_template_review.toml
./benchtester_linux_x86_64 ping --config examples/http_template_review.toml
./benchtester_linux_x86_64 run --config examples/http_template_review.toml