# 原子验证记录：首批证据回填

本页是公开的脱敏索引摘要，不是原始证据，也不替代验收判决。计划以 [清单](QUALIFICATION-CASE-MATRIX.md) 为准。当前只回填已逐项复核的变体；旧模块还有未复核候选。**一行 PASS 只适用于表内变体，不能标记整条要求或整族通过。**

## 已复核

| 用例 | 原子要求 | 本次变体与独立判据 | 原生 Linux x64 | 原生 Windows x64 |
|---|---|---|---|---|
| case-d06-01 | D06.01 | 延迟外键约束只在 SQLite COMMIT 生效；实际业务处理器执行一次；不把语句失败或进程崩溃冒充为此变体 | PASS | PASS |
| case-d06-02 | D06.02 | 同一 COMMIT 失败：独立 SQL 验证 Started 和 outbox 还在，audit 未出现成功；客户端未收到成功终态；同实例后续合法提交成功 | PASS | PASS |

复核模块：`terminal_deferred_commit_failure`，2026-12-16 05:36 北京。两端所选用例的源码指纹一致；固定源码候选 `ab9780cb1f42c665a1dec819b45ff2c82da157d9`，不是正式发布包。运行目录、原始轨迹及内部路径不公开。

| 原生平台 | Kernel SHA-256 | Python SDK wheel SHA-256 |
|---|---|---|
| Linux x64 | `950d478b5eb852e714e80cb51d4e9c4106c6532fd670a048d8828cb0f2288517` | `700f30247dadb7c5b5d2cdea2fcc1d0db70c56e075bc71959654df393dd0f5f3` |
| Windows x64 | `524a5648e8eb47b5e3beac8d8a3b8dcebe65248964b8d502b12f1d7028f93055` | `8a0370a1211f30da5f72ae110847354a1dfd0a5d90b5b63106fde6642f99de7d` |

## 下一批差额

- D06.01/02：审查并复用已有 DELETE/live、DELETE/outbox、audit INSERT 三个模块；原先 Linux-only 的平台限制与宿主退出方法单独核对，再决定哪些可在 Windows 原生补证。验证前不创建重复模块。
- D06.01/03：区别 COMMIT 失败、COMMIT 前宿主异常退出、COMMIT 后终态可追溯。上述成果没有覆盖崩溃窗口或后置回执。
