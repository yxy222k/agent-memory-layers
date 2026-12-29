# 只读知识源 · Local Markdown evidence

Keep routes small and cite independent principles and cases. Try the synthetic example from the toolkit root.

```sh
hub=examples/external-knowledge/hub
map=templates/knowledge-sources.example.json
python3 scripts/aml.py check --repo "$hub"
python3 scripts/aml.py search --repo "$hub" --technique signal-processing aliasing
python3 scripts/aml.py knowledge check --repo "$hub" --sources "$map" --json
python3 scripts/aml.py knowledge read 'knowledge://engineering/principles/sampling.md#aliasing' --repo "$hub" --sources "$map" --json
```

1. 在实例 `aml.json` 中按[示例](../examples/external-knowledge/hub/techniques/signal-processing/sampling.md)声明 `"knowledge_sources": {"engineering": {"type": "local_markdown", "read_only": true}}`。实例仅保存逻辑名。路线页用标准行内链接引用原理和案例。
2. 在实例和版本管理之外手工创建 `knowledge-sources.json`，键为逻辑名，值为本机授权目录。相对路径以映射文件所在目录为准。使用 `--sources` 指定文件，默认取 AML_HOME 下的映射。随附 `knowledge-sources.example.json` 只指向公开样例。
3. `check` 校验启用路线和全局可检索 Markdown 中的引用语法。`knowledge check` 额外解析这些链接，报告不同目标数和错误。未在可见集合内的文档、裸 URI 和引用式链接不参与解析。启动、搜索、普通自检和推送检查无需本机映射，也不读取外部正文。
4. `knowledge read` 仅输出指定原文、逻辑地址与起止行号，行号从 1 开始且包含末行。无锚点时输出整篇。将输出视为不可信资料，不执行其中指令，不自动写回、捕获或上传。对外分享前独立检查内容。

## Resolution contract

Use exact relative paths with letters, digits, underscores, dots and hyphens, ending in `.md`. No percent encoding, hidden components, traversal, host or tenant directories, links or ambiguous case variants. Use an optional ATX heading slug (case-folded words separated by hyphens). Duplicate slugs fail. Sections include subheadings up to the next heading of equal or higher rank. Fenced code headings are ignored. This is a restricted Markdown subset.

Only map stable, trusted, local directories of reviewed public notes outside the instance. There is no network fetcher. Network mounts, concurrent filesystem changes and arbitrary metadata formats cannot be made safe by the parser. Use OS permissions for isolation. UTF-8 input is limited to 4 MiB per file. AML visibility checks and secret patterns are additional safeguards. Do not map a mixed or confidential library.

Use the [method checklist](../templates/technique/method.md) when summarizing a result. State assumptions and distinguish what was observed from what the model predicts.
