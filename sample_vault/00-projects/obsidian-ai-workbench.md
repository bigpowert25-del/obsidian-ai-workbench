---
title: Obsidian AI 工作台
doc_type: project_index
project_id: obsidian-ai-workbench
status: mvp-ready
updated: 2026-07-15
summary: 用紧凑索引发现少量候选笔记，再按需读取原文并生成带来源回答的本地知识工作台。
tags: [Obsidian, AI, 本地知识, 项目索引]
source_ids: [douyin-7659728689983384442]
---

# Obsidian AI 工作台

## 目标

让本地 Agent 不扫描整个 Vault，也能理解项目目标、状态、稳定结论、来源和下一步。

## 当前状态

- MVP 已实现紧凑索引、候选检索、按需读取和带来源回答。
- 演示数据完全位于项目目录内的 `sample_vault`。
- 默认单次最多返回 5 个候选、读取 4 篇原文。

## 知识结构

- `project_index`：项目入口与状态。
- `decision`：有版本号、稳定性和来源的结论。
- `source`：外部来源的本地证据卡片。
- `task`：可执行的 Markdown 待办。

## 相关笔记

- [[../10-decisions/obsidian-ai-workbench-v1.0.0]]
- [[../20-sources/douyin-7659728689983384442]]
- [[../30-tasks/obsidian-ai-workbench-next]]
