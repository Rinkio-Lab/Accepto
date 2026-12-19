# 项目文档索引

> 最后更新：2026-08-01

---

## 文档地图

| 文档 | 内容概述 | 适用读者 | 何时阅读 |
|------|----------|----------|----------|
| [requirements.md](requirements.md) | 功能需求（FR-01~10）、非功能需求（NFR-01~04）、需求追溯表 | 开发者、PM | 新增/修改功能时 |
| [technical-spec.md](technical-spec.md) | 技术栈、架构、模块职责、API 规范、安全设计、配置规范 | 开发者 | 修改后端代码时 |
| [design-standards.md](design-standards.md) | 代码风格、命名规范、Git 提交规范、前端约定、测试规范 | 开发者 | 写任何代码前 |
| [workflow.md](workflow.md) | 环境搭建、开发循环、手动验证清单、安全回归用例、日志流程 | 开发者 | 每次开发前 |
| [known-issues.md](known-issues.md) | 14 项已知问题清单（S/B/H 编号），含修复建议与回归用例 | 开发者 | 改 security/routes/index.html 前必读 |

---

## 相关资源

| 资源 | 路径 | 说明 |
|------|------|------|
| 开发日志 | `../devlog/` | 每日开发日志与 BACKLOG |
| 工作指南 | `../CLAUDE.md` | Claude Code 行为指南 |
| 主 README | `../README.md` | 项目介绍与快速入门 |

---

## 维护约定

1. **文档与代码同步**：修改功能/API/架构时，必须同步更新对应的 docs/ 文档
2. **新增需求**：在 `requirements.md` 中分配 FR 编号，更新追溯表
3. **修复已知问题**：更新 `known-issues.md` 中对应条目的状态，同步更新 `devlog/BACKLOG.md`
4. **版本标记**：重大文档变更时更新页眉的"最后更新"日期
5. **参照设计规范**：文档编写规则见 [design-standards.md](design-standards.md)
