# 开发日志说明

## 目录结构

```
devlog/
├── README.md         # 本文件：日志机制说明
├── TEMPLATE.md       # 每日日志模板
├── BACKLOG.md        # 主 TODO 清单（持久化状态追踪）
├── YYYY-MM-DD.md     # 每日开发日志
└── ...
```

## 日志文件命名规则

- 格式：`YYYY-MM-DD.md`
- 每天一个文件，记录当日的开发活动
- 即使当天无开发活动，也可创建空白日志保持连续性

## 每日日志字段说明

| 字段 | 说明 |
|------|------|
| 今日主题 | 一句话总结当天工作 |
| 今日完成 | 已完成的条目（`- [x]`），标注涉及文件和关联 TODO |
| 进行中 / 待办 | 未完成的条目（`- [ ]`） |
| 决策与问题记录 | 技术决策、遇到的问题、选择理由 |
| Git 提交 | 由 `scripts/gen_devlog.py` 自动填充 |
| 明日计划 | 下一个工作日的计划 |

## 自动化工具

```bash
# 自动生成/更新今日日志（从 git log 提取提交记录）
uv run python scripts/gen_devlog.py

# 指定日期
uv run python scripts/gen_devlog.py --date 2026-08-02
```

### 工作原理

1. 若目标日期的日志文件不存在 → 从 `TEMPLATE.md` 复制创建
2. 从 git log 收集当日的提交记录
3. 幂等追加：已存在于文件中的 commit hash 不会重复添加

### 手动填写

`## Git 提交` 以外的章节（今日主题、完成/待办、决策记录、明日计划）需要**手动填写**。

## 与 BACKLOG.md 和 known-issues.md 的关系

```
docs/known-issues.md          devlog/BACKLOG.md
（问题详情 + 修复建议）        （TODO 状态追踪 + 优先级）
        │                            │
        └──── S-01 ↔ TODO-001 ──────┘
                     │
              devlog/YYYY-MM-DD.md
              （日常记录引用 TODO-001）
```

- `docs/known-issues.md`：记录问题的**详情**（位置、根因、修复建议、回归用例）
- `devlog/BACKLOG.md`：追踪问题的**状态**（待办/进行中/已完成）和优先级
- 每日日志中引用 BACKLOG 条目编号（如 `TODO-001`）

## 日志索引

| 日期 | 主题 | 关键提交 |
|------|------|----------|
| [2026-08-01](2026-08-01.md) | 项目文档体系初始化 | — |
