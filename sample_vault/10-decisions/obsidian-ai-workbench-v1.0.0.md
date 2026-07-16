---
title: 存储与检索边界 v1.0.0
doc_type: decision
project_id: obsidian-ai-workbench
status: accepted
version: 1.0.0
stability: stable
updated: 2026-07-15
summary: 稳定结论是问答时只使用紧凑元数据索引发现少量候选，再读取候选原文；不把整个 Vault 注入上下文。
tags: [稳定结论, 检索, 隐私, 版本化]
source_ids: [douyin-7659728689983384442]
---

# 存储与检索边界 v1.0.0

## 稳定结论

- 索引只保存 frontmatter、标题层级和定位信息，不复制笔记正文。
- 每次问答先锁定一个项目，再返回少量候选；默认最多读取 4 篇原文。
- 项目事实必须能追溯到 `source` 笔记，稳定决定必须带版本号与稳定性。
- 真实共享 Vault 不属于这个 MVP 的可写范围。

## 依据

- 来源 `douyin-7659728689983384442` 强调稳定分类、项目索引、版本化结论和按需读取。

## 变更规则

新结论先创建新版本；旧版本保留，用 `status: superseded` 标记，不静默覆盖。
