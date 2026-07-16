# 隔离的 AI 可读 Obsidian 工作台 MVP

这是一个可直接运行的本地 CLI：它先用紧凑索引找到少量候选笔记，再只读取候选原文，最后回答项目问题并列出来源。

> **English summary:** An offline, isolated Obsidian indexing and source-grounded project Q&A CLI.

项目来源：[抖音视频 7659728689983384442](https://www.douyin.com/video/7659728689983384442)。实现遵循研究文档中的核心判断：稳定分类、机器可读项目索引、版本化结论、少量候选检索和按需读取。与 Obsidian 产品、视频内容和本地原创代码的边界见 [ATTRIBUTION.md](./ATTRIBUTION.md)。

## 安全边界

- 默认且一键演示只读取、写入本目录的 `sample_vault/`。
- 不包含用户真实 Vault 的路径，也不会自动发现系统中的其他 Vault。
- CLI 在代码层拒绝项目目录之外的 Vault；即使误传真实 Vault 路径也会在读写前退出。
- 问答阶段读取路径必须位于显式 `--vault` 根目录内，`../` 或绝对路径逃逸会被拒绝。
- 索引只保存 frontmatter、标题层级和相对路径，不复制笔记正文。
- 示例内容全部是本项目演示数据，不是共享记忆的副本。

## 30 秒运行

要求：Python 3.10+，无第三方依赖。

```bash
./run_demo.sh
```

演示会依次：

1. 为示例 Vault 建立 `.ai-workbench/index.json`；
2. 验证 frontmatter、来源引用和 Markdown 待办；
3. 提问“Obsidian AI 工作台目前有哪些稳定结论和下一步？”；
4. 显示不超过 5 条候选、实际读取的不超过 4 篇笔记，以及带抖音链接的回答。

## CLI

```bash
# 建索引
python3 workbench.py --vault ./sample_vault index

# 只查紧凑索引，不打开笔记正文
python3 workbench.py --vault ./sample_vault search "Obsidian 工作台 稳定结论" --limit 3

# 按路径只读一篇原文
python3 workbench.py --vault ./sample_vault read \
  10-decisions/obsidian-ai-workbench-v1.0.0.md

# 问答：先锁定项目，再显示候选和实际读取清单
python3 workbench.py --vault ./sample_vault ask \
  "Obsidian AI 工作台有哪些稳定结论、来源和下一步？" \
  --candidate-limit 5 --max-reads 4

# 验证知识结构
python3 workbench.py --vault ./sample_vault validate
```

若问题里的项目名称不明确，可显式指定：

```bash
python3 workbench.py --vault ./sample_vault ask \
  "现在做到哪了？" --project obsidian-ai-workbench
```

## 笔记协议

每篇 Markdown 必须包含 frontmatter。MVP 支持四种 `doc_type`：

| 类型 | 用途 | 关键字段 |
|---|---|---|
| `project_index` | 项目的机器入口 | `project_id`、`status`、`updated`、`summary`、`source_ids` |
| `decision` | 版本化稳定结论 | `version`、`stability`、`source_ids` |
| `source` | 外部证据卡片 | `source_id`、`source_url`、`accessed` |
| `task` | 下一步与完成状态 | `project_id`、Markdown checkbox |

`decision` 不静默覆盖：新结论创建新版本，旧结论可改为 `status: superseded`。`stability: stable` 才会进入回答的“稳定结论”。

## 工作方式

```text
Markdown 笔记
   ↓ 离线建立索引
frontmatter + 标题 + 路径（无正文）
   ↓ 问题匹配并锁定 project_id
最多 N 条候选
   ↓ 路径边界检查后按需打开
最多 M 篇原文
   ↓
状态 + 稳定结论 + 待办 + 来源链接
```

这是一个确定性、离线的 MVP，因此回答采用结构化抽取，不调用远程大模型。后续可在“读取候选”之后接本地或远程 LLM，但候选上限、来源链接和路径隔离应继续保留。

## 测试

```bash
python3 -m unittest discover -s tests -v
```

测试覆盖：索引不含正文、项目间不串数据、问答包含稳定结论/待办/来源、路径逃逸拒绝、示例 Vault 结构验证。

## 许可证

项目原创代码和示例数据采用 [MIT License](./LICENSE)。默认演示完全离线运行，不包含真实 Obsidian Vault 内容。
