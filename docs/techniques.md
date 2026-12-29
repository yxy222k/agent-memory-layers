# 技术路线导航 · Technique navigation

在 Hub 中用 `techniques/<topic>/` 组织跨项目复用的方法。先看主题的 `MEMORY.md` 选路线，再看方法页的可观测量、竞争解释、排他实验与适用边界。产品配置、租户数据和现场原始记录仍留在原作用域。独立产品模式及未启用路线的旧 Hub 保持原行为。

## 用公开示例试查

从框架根目录运行。示例为虚构的本地实验，只有两个主题，不要求配置产品、模型账号或外部知识库。

```sh
python3 scripts/aml.py check --repo examples/technique-hub
python3 scripts/aml.py start --repo examples/technique-hub --host lab --agent demo
python3 scripts/aml.py search --repo examples/technique-hub --technique motion-control "vibration"
bash scripts/search.sh --technique signal-processing "aliasing" examples/technique-hub
```

- [运动控制](../examples/technique-hub/techniques/motion-control/MEMORY.md) 包含接近方向导致的定位偏差与运动后振动。两侧均值之差能否排除固定偏置？还需要什么实验区分机械回差与控制迟滞？
- [信号处理](../examples/technique-hub/techniques/signal-processing/MEMORY.md) 包含采样和滤波。固定 130 Hz 分量在 200 samples/s 下表现为 70 Hz。模拟时只把采样率改为 240 samples/s，该分量移到 110 Hz，真实 70 Hz 分量仍在原位。改变采样率前须保持信号源、模拟带宽和时钟精度不变。

## 新建或接入

```sh
# 仅技术路线
python3 scripts/aml.py init demo-methods --mode hub --local-only --techniques motion-control,signal-processing
# 产品与技术路线并存
python3 scripts/aml.py init demo-mixed --mode hub --local-only --products axis --techniques motion-control
```

使用 `--techniques` 时，目标须为空或仅含 Git 元数据。未指定 `--products` 时不生成样例产品。省略 `--local-only` 仍沿用原同步策略。若需 Git 提交与预推送钩子，先在目标目录初始化 Git。初始化不授予维护权限。

已有 Hub 由负责人单独在 `aml.json` 中加入 `"techniques": {"enabled": true}`，并从[入口模板](../templates/technique/MEMORY.md)和[方法模板](../templates/technique/method.md)建立第一个主题。替换模板中的 `{{topic}}`，使用小写英文、数字和单连字符，例如 `motion-control`。已有实例需要使用支持此功能的 CLI。旧实例内的程序、配置和受管指令不会随框架升级自动改写。

## 检索与启动

| 参数 | 可见范围 |
|---|---|
| 无范围参数 | 原有可见内容和已启用的公共路线 |
| `--product` | 延续产品检索边界，不混入路线 |
| `--product` 与 `--tenant` | 延续产品和指定租户的边界，不混入路线 |
| `--technique <topic>` | 仅该主题的直属公开 Markdown 页 |
| 技术参数与产品或租户参数混用 | 拒绝 |
| 未知、停用或缺少有效入口的主题 | 拒绝，不回退到全局 |

启动清单仅在 READ-ON-DEMAND 中提供入口、检索命令及最多六个公开索引中的简短方法文件名。文件名提示仅用于选题，不能代替检索。启动时不读取方法正文。检索结果给出文件、行号和命中行，回答前要回读方法页，保留变量、数值、单位、适用条件及排他实验的归因限制。正则语法以实际检索后端为准。

## 页面检查和写入边界

- 每个主题必须有 `MEMORY.md`，沿用记忆索引行数及容量预算。方法文件名以英文字母或数字开头，后续可用字母、数字、连字符和下划线，以 `.md` 结尾。目录内只放直属公开页。隐藏文件、嵌套目录、链接文件、私有配置、客户端指令及非公开记录会触发检查。无效页面不参与技术检索。
- 用标准行内 Markdown 链接指向同主题的现有公开文件，例如 [采样方法](../examples/technique-hub/techniques/signal-processing/sampling.md)中的相对链接。按文件检查，不解析标题锚点或引用式链接。可另行声明[只读知识源](knowledge-sources.md)，用 `knowledge://` 引用原理与案例。断链、跨目录和其他外部行内链接阻止该主题被检索。检索不会跟随链接读取其他目录。
- `check` 检查启用的全部主题。预推送检查也拒绝无效的技术路线。客户端正文与元数据仍需人工脱敏，自动检查不能判断所有语义。
- 日常捕获不写入技术目录，Stop 不负责合入。明确开启本地授权维护后，直属页可走[显式审阅流程](dreaming.md)，仍需完整的基线、补丁 SHA256、候选树和用户确认。负责人保护清单始终生效。多机模式保留人工整理流程。
