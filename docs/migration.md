# Upgrade and rollback · 升级与回退

The public toolkit and an initialized memory repository are separate. Pulling toolkit changes leaves existing runtime copies, memory pages, mappings, policies and client hooks untouched. Use Python 3.9 or later. No new packages are needed.

## 验证升级

1. 保存实例当前提交、未提交内容和受管配置的本地备份。在独立副本中先用原版 CLI 对实例运行 `check`，再用新版对同一实例复查。框架源码根目录不是已初始化实例。
2. 从框架根目录运行下面的公开验证。保留旧的 `aml eval` 题集、答案和评分结果，用独立脚本评估检索。
3. 逐项启用功能。仅需要产品检索时不改配置。需要跨产品导航时按[技术路线](techniques.md)添加入口和方法页。需要外部原文时按[知识源](knowledge-sources.md)声明逻辑名，在版本库外配置本机映射，再运行 `knowledge check`。
4. 按现有的程序升级流程审阅实例中的脚本差异。仅当客户端确实要改用新版时，单独核对受管指令、启动和 Stop 钩子。以新会话核实作用域与回执，勿把真实数据写入公开示例。原有写入策略、负责人保护和[维护审批](dreaming.md)继续生效。

```sh
python3 scripts/aml.py check --repo examples/precision-stage-hub
python3 scripts/aml.py check --repo examples/technique-hub
python3 scripts/aml.py knowledge check --repo examples/external-knowledge/hub --sources templates/knowledge-sources.example.json
python3 -B -m unittest discover -s tests
python3 benchmarks/retrieval/evaluate.py
```

## 回退

若实例自检或作用域验证出现新差异，停止切换。按备份恢复本次改动的程序、配置和受管块。旧 CLI 可能拒绝 `knowledge://` 链接，回退前同步恢复相关路线页。保留期间新增的工作记录。再次执行实例自检并确认启动、检索和 Stop 行为。外部库无须修改。
