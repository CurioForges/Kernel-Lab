# 可靠性验收：原子要求与共享用例清单

这是**施工清单，不是验收结果**。权威语义仍来自 [QUALIFICATION-v1](QUALIFICATION-v1.md) 和固定候选的公开契约。
机器可读真源：[qualification-plan.json](../scenarios/qualification-plan.json)。现有模块目录见 [IMPLEMENTATION-STATUS](IMPLEMENTATION-STATUS.md)。

- 规范来源提交：`03d4d9ee6684c1d7d13a6ecc5e2edadfcc147da7`。
- 136 个场景族 → 483 条判定项 → 478 条去重后的判定项（5 条等价入口保留映射）。
- 133 个共享测试方案，其中 127 个复用同次实验验证多个判定项。
- 本轮资格范围原生 Linux/Windows x64。没有执行不等于失败；其他平台不算通过。长期场景保留 G2/G3 前置门槛。
- 表中的旧模块是复用候选，不是原子要求已验收；更细的样本和未验证部分在 JSON 的 known_sample_candidates。

## 结构与实施顺序

1. **先读取要求**：场景族是索引；每条判定项用稳定 ID。各参数值、平台、SDK、故障切点逐变体独立记录，不能被一个通过结果代替。JSON 的 matrix_axes 显式补充最容易误合并的矩阵；同一判定项文字中的其他变体同样必做。
2. **再看等价与复用**：只有触发条件、预期和独立判据相同才合并为同一判定项；原 ID 保留。相同环境但断言不同的，可以复用一次实验但必须分别打勾。组合负载和单因素结果不能互证。
3. **先盘点再补测**：逐一核对旧模块的真实断言和证据，把样本映射到明确的平台、制品和变体；覆盖不足就扩充同一用例，避免重写。再按规范 §9.1 顺序补缺：账本/身份/故障切点优先，其次资源隔离、各 SDK/平台和组合场景。固定候选样本不能冒充正式发布包验收。
4. **验收单独留证**：每个执行单元记录用例、原子 ID、变体、平台/SDK、候选及摘要、实际切点、独立判据和 PASS/FAIL/INFRA_ERROR/NOT_RUN/N/A/SPEC_GAP；有缺口不能整族通过。正式 72h/30d 不与短测混记。

## 场景族 → 原子要求 → 用例

| 场景族 | 原子要求 | 共享用例 ID（可在 JSON 搜索） | 现有复用候选 |
|---|---|---|---|
| A01 | A01.01, A01.02, A01.03, A01.04, A01.05 | case-a01-remaining, case-boot-empty-attach | empty_boot_attach |
| A02 | A02.01, A02.02, A02.03, A02.04, A02.05 | case-a02-remaining | invalid_attach |
| A03 | A03.01, A03.02, A03.03, A03.04 | case-a03-remaining | invalid_attach |
| A04 | A04.01, A04.02, A04.03, A04.04 | case-a04-remaining | — |
| A05 | A05.01, A05.02, A05.03, A05.04 | case-a05-remaining | — |
| A06 | A06.01, A06.02, A06.03 | case-a06-remaining | subprocess_stdio_is_not_ipc |
| A07 | A07.01, A07.02, A07.03 | case-a07-remaining | constitution_static_source_checks |
| A08 | A08.01, A08.02, A08.03, A08.04 | case-a08-remaining | schema_and_history_checks |
| A09 | A09.01, A09.02, A09.03 | case-db-owner-race | owner_lock |
| A10 | A10.01, A10.02, A10.03 | case-instance-identity | instance_isolation |
| B01 | B01.01, B01.02, B01.03, B01.04 | case-b01-remaining | registration_accept |
| B02 | B02.01, B02.02, B02.03 | case-b02-remaining | registration_reject_atomic |
| B03 | B03.01, B03.02, B03.03 | case-b03-remaining | registration_limits |
| B04 | B04.01, B04.02, B04.03, B04.04, B04.05 | case-b04-remaining | schema_registration_limits |
| B05 | B05.01, B05.02, B05.03, B05.04 | case-admission-contract | admission, message_admission_contract |
| B06 | B06.01, B06.02, B06.03, B06.04 | case-reply-contract | admission, message_response_contract |
| B07 | B07.01, B07.02, B07.03 | case-mixed-fanout | wire_identity |
| B08 | B08.01, B08.02, B08.03 | case-b08-remaining, case-rolling-contract | rolling_generation_contracts |
| B09 | B09.01, B09.02, B09.03, B09.04 | case-b09-remaining | handler_discovery_views |
| B10 | B10.01, B10.02, B10.03, B10.04 | case-b10-remaining | handler_discovery_views |
| B11 | B11.01, B11.02, B11.03, B11.04 | case-cli-examples | cli_example_roundtrip |
| C01 | C01.01, C01.02, C01.03 | case-c01-remaining | delivery_policy_trajectories, load |
| C02 | C02.01, C02.02, C02.03, C02.04 | case-mixed-fanout | wire_identity |
| C03 | C03.01, C03.02, C03.03, C03.04, C03.05 | case-c03-remaining | wire_identity |
| C04 | C04.01, C04.02, C04.03 | case-c04-remaining | — |
| C05 | C05.01, C05.02, C05.03, C05.04 | case-c05-remaining | wire_identity |
| C06 | C06.01, C06.02, C06.03 | case-c06-remaining, case-instance-identity | — |
| C07 | C07.01, C07.02, C07.03 | case-c07-remaining | — |
| C08 | C08.01, C08.02, C08.03 | case-c08-remaining | admission, target_lifecycle_admission |
| C09 | C09.01, C09.02, C09.03 | case-source-detach | source_disconnect |
| C10 | C10.01, C10.02, C10.03, C10.04 | case-terminal-drain | — |
| C11 | C11.01, C11.02, C11.03 | case-c11-remaining, case-domain-self-control | — |
| C12 | C12.01, C12.02, C12.03 | case-ephemeral-backpressure | wire_identity |
| C13 | C13.01, C13.02, C13.03 | case-c13-remaining | — |
| D01 | D01.01, D01.02, D01.03 | case-d01-remaining | outbox_write_failure |
| D02 | D02.01, D02.02 | case-d02-remaining, case-source-detach | — |
| D03 | D03.01, D03.02, D03.03 | case-d03-remaining | — |
| D04 | D04.01, D04.02, D04.03 | case-d04-remaining | durable_received_update_abort, durable_started_update_abort |
| D05 | D05.01, D05.02, D05.03 | case-d05-remaining | crash, target_exit |
| D06 | D06.01, D06.02, D06.03 | case-d06-remaining | terminal_deferred_commit_failure, terminal_messages_delete_abort, terminal_outbox_delete_abort, terminal_write_failure |
| D07 | D07.01, D07.02, D07.03 | case-d07-remaining | — |
| D08 | D08.01, D08.02, D08.03, D08.04 | case-transaction-cp08 | crash |
| D09 | D09.01, D09.02, D09.03 | case-transaction-cp08 | recovery_abort, recovery_outbox_delete_abort |
| D10 | D10.01, D10.02, D10.03, D10.04 | case-d10-remaining | — |
| D11 | D11.01, D11.02, D11.03, D11.04 | case-d11-remaining | corrupt_outbox |
| D12 | D12.01, D12.02, D12.03 | case-d12-remaining | — |
| D13 | D13.01, D13.02, D13.03 | case-d13-remaining | — |
| D14 | D14.01, D14.02, D14.03 | case-db-owner-race | database_owner_race |
| E01 | E01.01, E01.02, E01.03, E01.04, E01.05 | case-e01-remaining | durable_backpressure |
| E02 | E02.01, E02.02, E02.03, E02.04 | case-ephemeral-backpressure | — |
| E03 | E03.01, E03.02, E03.03, E03.04 | case-e03-remaining | — |
| E04 | E04.01, E04.02, E04.03 | case-e04-remaining | — |
| E05 | E05.01, E05.02, E05.03 | case-e05-remaining | target_exit |
| E06 | E06.01, E06.02, E06.03 | case-e06-remaining | — |
| E07 | E07.01, E07.02, E07.03 | case-e07-remaining | — |
| E08 | E08.01, E08.02, E08.03 | case-e08-remaining | — |
| E09 | E09.01, E09.02, E09.03, E09.04 | case-e09-remaining | — |
| E10 | E10.01, E10.02, E10.03, E10.04 | case-e10-remaining | — |
| F01 | F01.01, F01.02, F01.03, F01.04, F01.05, F01.06 | case-f01-remaining | storage |
| F02 | F02.01, F02.02, F02.03 | case-f02-remaining | storage_ownership |
| F03 | F03.01, F03.02, F03.03, F03.04 | case-f03-remaining | storage_concurrent_consistency |
| F04 | F04.01, F04.02, F04.03, F04.04, F04.05 | case-storage-filter-and-index | storage_filters |
| F05 | F05.01, F05.02, F05.03 | case-f05-remaining, case-storage-filter-and-index | storage_index_rebuild_consistency |
| F06 | F06.01, F06.02, F06.03, F06.04 | case-f06-remaining | storage_field_registration_atomicity |
| F07 | F07.01, F07.02, F07.03, F07.04 | case-storage-sort-all | storage_pagination |
| F08 | F08.01, F08.02, F08.03, F08.04 | case-storage-byte-budget, case-storage-row-budget | storage_page_byte_limit_boundaries, storage_page_row_limit_boundaries |
| F09 | F09.01, F09.02, F09.03, F09.04 | case-f09-remaining | storage_pagination |
| F10 | F10.01, F10.02, F10.03, F10.04 | case-storage-keyset-live | storage_page_interleaved_writes |
| F11 | F11.01, F11.02, F11.03, F11.04 | case-storage-stored-json | storage_corrupt_json_is_not_null |
| F12 | F12.01, F12.02, F12.03, F12.04 | case-f12-remaining | storage_pending_order_quota |
| G01 | G01.01, G01.02, G01.03, G01.04 | case-python-node-object-close, case-rust-object-adopt | object_python_lifecycle |
| G02 | G02.01, G02.02, G02.03, G02.04 | case-python-node-object-close, case-rust-object-adopt | object_python_lifecycle |
| G03 | G03.01, G03.02, G03.03 | case-g03-remaining | — |
| G04 | G04.01, G04.02, G04.03, G04.04 | case-cross-sdk-object-ref, case-g04-remaining | — |
| G05 | G05.01, G05.02, G05.03, G05.04 | case-g05-remaining | — |
| G06 | G06.01, G06.02, G06.03, G06.04 | case-g06-remaining | — |
| G07 | G07.01, G07.02, G07.03 | case-g07-remaining | objects |
| G08 | G08.01, G08.02, G08.03, G08.04 | case-cross-sdk-object-ref | object_python_reference_roundtrip |
| G09 | G09.01, G09.02, G09.03, G09.04 | case-g09-remaining | — |
| H01 | H01.01, H01.02, H01.03 | case-h01-remaining | log_mode_isolation |
| H02 | H02.01, H02.02, H02.03 | case-log-spool-lock | log_spool_locked_database |
| H03 | H03.01, H03.02, H03.03, H03.04 | case-h03-remaining | log_spool_import_cutpoints |
| H04 | H04.01, H04.02 | case-h04-remaining | — |
| H05 | H05.01, H05.02, H05.03, H05.04 | case-h05-remaining, case-log-spool-lock | log_history_byte_budget, log_history_cursors |
| H06 | H06.01, H06.02, H06.03, H06.04, H06.05, H06.06 | case-h06-remaining | progress_state_isolation |
| H07 | H07.01, H07.02, H07.03, H07.04 | case-h07-remaining | system_stream_subscription_lifecycle |
| H08 | H08.01, H08.02, H08.03, H08.04 | case-h08-remaining, case-observer-overload | — |
| H09 | H09.01, H09.02, H09.03 | case-bounded-observer-query | observer_queries_bounded |
| H10 | H10.01, H10.02, H10.03, H10.04, H10.05 | case-progressive-observer | observer_lifecycle_snapshots, observer_restart_streams |
| H11 | H11.01, H11.02, H11.03, H11.04 | case-observer-overload, case-progressive-observer | observer_restart_streams |
| H12 | H12.01, H12.02, H12.03, H12.04 | case-h12-remaining, case-progressive-observer | observer_instance_counter_deltas |
| H13 | H13.01, H13.02, H13.03, H13.04 | case-h13-remaining | notify_telemetry_semantics |
| H14 | H14.01, H14.02, H14.03, H14.04 | case-bounded-observer-query | node_observer_parameters, observer_queries_bounded |
| J01 | J01.01, J01.02, J01.03, J01.04 | case-j01-remaining | invalid_attach, supervisor_public_lifecycle |
| J02 | J02.01, J02.02, J02.03, J02.04 | case-j02-remaining | candidate_startup_rejections |
| J03 | J03.01, J03.02, J03.03, J03.04 | case-rolling-contract | rolling |
| J04 | J04.01, J04.02, J04.03 | case-j04-remaining | rolling |
| J05 | J05.01, J05.02 | case-j05-remaining | boot_file_update_specs |
| J06 | J06.01, J06.02, J06.03 | case-j06-remaining | dynamic_update_spec_sources |
| J07 | J07.01, J07.02, J07.03, J07.04 | case-domain-self-control, case-j07-remaining | concurrent_supervisor_update_stop |
| J08 | J08.01, J08.02, J08.03, J08.04 | case-j08-remaining | — |
| J09 | J09.01, J09.02, J09.03 | case-terminal-drain | domain_terminal_transport_drain |
| J10 | J10.01, J10.02, J10.03 | case-j10-remaining | supervisor_restart_limits |
| J11 | J11.01, J11.02, J11.03, J11.04 | case-j11-remaining | — |
| J12 | J12.01, J12.02, J12.03, J12.04 | case-j12-remaining | process_group_crash |
| J13 | J13.01, J13.02, J13.03 | case-j13-remaining | — |
| J14 | J14.01, J14.02, J14.03 | case-j14-remaining | supervisor_repeated_lifecycles |
| K01 | K01.01, K01.02, K01.03 | case-k01-remaining | — |
| K02 | K02.01, K02.02 | case-k02-remaining | — |
| K03 | K03.01, K03.02, K03.03 | case-k03-remaining | — |
| K04 | K04.01, K04.02, K04.03 | case-k04-remaining | — |
| K05 | K05.01, K05.02, K05.03, K05.04 | case-k05-remaining | — |
| K06 | K06.01, K06.02, K06.03, K06.04 | case-k06-remaining | — |
| K07 | K07.01, K07.02, K07.03, K07.04 | case-k07-remaining | control_auth |
| K08 | K08.01, K08.02, K08.03, K08.04 | case-k08-remaining | invalid_attach |
| K09 | K09.01, K09.02, K09.03, K09.04 | case-k09-remaining | — |
| K10 | K10.01, K10.02, K10.03 | case-instance-identity, case-k10-remaining | — |
| L01 | L01.01, L01.02, L01.03 | case-l01-remaining | — |
| L02 | L02.01, L02.02, L02.03 | case-l02-remaining | — |
| L03 | L03.01, L03.02, L03.03 | case-l03-remaining | — |
| L04 | L04.01, L04.02 | case-l04-remaining | — |
| L05 | L05.01, L05.02, L05.03, L05.04 | case-l05-remaining | — |
| L06 | L06.01, L06.02, L06.03 | case-l06-remaining | — |
| L07 | L07.01, L07.02, L07.03, L07.04 | case-l07-remaining | — |
| L08 | L08.01, L08.02, L08.03, L08.04 | case-l08-remaining | — |
| M01 | M01.01, M01.02, M01.03 | case-m01-remaining | — |
| M02 | M02.01, M02.02, M02.03 | case-m02-remaining | — |
| M03 | M03.01, M03.02, M03.03 | case-m03-remaining | — |
| M04 | M04.01, M04.02, M04.03 | case-m04-remaining | — |
| M05 | M05.01, M05.02, M05.03 | case-m05-remaining | — |
| M06 | M06.01, M06.02, M06.03 | case-m06-remaining | — |
| M07 | M07.01, M07.02, M07.03, M07.04 | case-m07-remaining | — |
| M08 | M08.01, M08.02, M08.03 | case-m08-remaining | — |
| M09 | M09.01, M09.02, M09.03 | case-m09-remaining | — |
| M10 | M10.01, M10.02, M10.03, M10.04 | case-m10-remaining | — |
| M11 | M11.01, M11.02, M11.03 | case-m11-remaining | — |

## 逐条判定及用例索引

### A01

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| A01.01 | 正常启动与预装域可用 | case-a01-remaining |
| A01.02 | 零域启动且 C4 根登记 | case-boot-empty-attach |
| A01.03 | 配置装配按 spec | case-boot-empty-attach |
| A01.04 | 动态 attach 路由就绪 | case-boot-empty-attach |
| A01.05 | 实际发布包版本及路径一致 | case-boot-empty-attach |

### A02

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| A02.01 | 缺入口与错工作目录各拒绝 | case-a02-remaining |
| A02.02 | 未知字段与错误类型各拒绝 | case-a02-remaining |
| A02.03 | 重复域不替换旧域 | case-a02-remaining |
| A02.04 | 非法域名与 handler 名分别拒绝 | case-a02-remaining |
| A02.05 | 拒绝后无残余 PID/路由且原实例仍可用 | case-a02-remaining |

### A03

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| A03.01 | 保留变量覆盖与大小写别名冲突各拒绝 | case-a03-remaining |
| A03.02 | 非法 env 键和值各拒绝 | case-a03-remaining |
| A03.03 | 合法覆盖仅子域可见 | case-a03-remaining |
| A03.04 | 兄弟域与宿主环境不变 | case-a03-remaining |

### A04

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| A04.01 | 消息来源由端点确定 | case-a04-remaining |
| A04.02 | 日志来源由端点确定 | case-a04-remaining |
| A04.03 | 目标归属由内核判定 | case-a04-remaining |
| A04.04 | 非权威域回执不能推进真实账本 | case-a04-remaining |

### A05

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| A05.01 | 重启后旧端点不能注册或投递 | case-a05-remaining |
| A05.02 | 重复 attach 不复用有效端点 | case-a05-remaining |
| A05.03 | 滚动后旧端点失效而绑定旧任务的合法回执可排空 | case-a05-remaining |
| A05.04 | 合法新端点唯一 | case-a05-remaining |

### A06

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| A06.01 | stdout/stderr 大量 JSON 与协议形状仅为日志 | case-a06-remaining |
| A06.02 | 普通文本与截断行诊断可归因 | case-a06-remaining |
| A06.03 | 真实业务 IPC 仍按原身份执行 | case-a06-remaining |

### A07

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| A07.01 | 三 SDK 静态样例分别检查私有导入、直接 SQLite、专用端点、C4 路径 | case-a07-remaining |
| A07.02 | 公共 SDK 与合法第三方库通过 | case-a07-remaining |
| A07.03 | 间接调用明确不在证明范围 | case-a07-remaining |

### A08

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| A08.01 | 配置启动对核心漂移按范围拒绝 | case-a08-remaining |
| A08.02 | --check 识别域表漂移和缺列 | case-a08-remaining |
| A08.03 | --check 发现非法历史而正常启动不冒称全扫 | case-a08-remaining |
| A08.04 | 任何入口均不修表或删历史 | case-a08-remaining |

### A09

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| A09.01 | 同库并发独占含别名路径 | case-db-owner-race |
| A09.02 | 活实例阻止维护进程写入 | case-db-owner-race |
| A09.03 | 故障退出后锁释放，下一合法所有者可启动 | case-db-owner-race |

### A10

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| A10.01 | 两实例同域名而 DB/root/端点/监听相互独立 | case-instance-identity |
| A10.02 | CLI 选择明确且不串实例 | case-instance-identity |
| A10.03 | 同 seq 的不同内核身份不碰撞 | case-instance-identity |

### B01

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| B01.01 | 三 SDK 合法多 handler 注册 | case-b01-remaining |
| B01.02 | 同 handler 多类型路由准确 | case-b01-remaining |
| B01.03 | 版本与示例契约可发现 | case-b01-remaining |
| B01.04 | 各合法请求按命中契约执行 | case-b01-remaining |

### B02

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| B02.01 | 单坏项使整批拒绝（重复名、重复类型、空 purpose、错 version、缺 schema、缺 example、示例无效分别跑） | case-b02-remaining |
| B02.02 | 无半注册 | case-b02-remaining |
| B02.03 | 旧路由与契约保持 | case-b02-remaining |

### B03

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| B03.01 | 每个维度界前/界上/界后（128 handlers、32 types、128 UTF-8 字节、1 MiB 声明） | case-b03-remaining |
| B03.02 | 失败不留部分路由 | case-b03-remaining |
| B03.03 | 证据记录实际序列化字节 | case-b03-remaining |

### B04

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| B04.01 | 16 KiB/32 层/512 展开节点分别低于、等于、超过 | case-b04-remaining |
| B04.02 | 本地引用合法 | case-b04-remaining |
| B04.03 | 循环、动态引用、嵌套 id 分别拒绝 | case-b04-remaining |
| B04.04 | 复杂 regex 预算按契约评估 | case-b04-remaining |
| B04.05 | 无网络解析且耗时/内存有界 | case-b04-remaining |

### B05

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| B05.01 | params 非对象/数据非法/类型不支持/未知字段/缺字段各拒绝 | case-admission-contract |
| B05.02 | null 与缺失分别判定 | case-admission-contract |
| B05.03 | 合法 JSON 原始值原样可达 | case-admission-contract |
| B05.04 | 拒绝项独立执行计数为零 | case-admission-contract |

### B06

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| B06.01 | 结构化业务失败保真 | case-reply-contract |
| B06.02 | 未处理异常显式失败 | case-reply-contract |
| B06.03 | 非法成功结构拒绝 | case-reply-contract |
| B06.04 | 已有副作用的错误输出不得报成功或自动重做 | case-reply-contract |

### B07

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| B07.01 | 同批目标各按目标契约准入 | case-mixed-fanout |
| B07.02 | 非法子有独立终态 | case-mixed-fanout |
| B07.03 | 合法子执行不受阻 | case-mixed-fanout |

### B08

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| B08.01 | 注册注销与调用竞态按投递绑定 | case-b08-remaining |
| B08.02 | 未提交候选契约不可见 | case-rolling-contract |
| B08.03 | 旧在途完成按旧 Schema，不按新 Schema 重验 | case-rolling-contract |

### B09

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| B09.01 | SDK/协议/控制/CLI 离线各自入口 | case-b09-remaining |
| B09.02 | directory/full、scope、inactive、精确 AND、类型筛选分别核对 | case-b09-remaining |
| B09.03 | 仅 CLI 裁剪具体类型 | case-b09-remaining |
| B09.04 | 帮助不执行示例 | case-b09-remaining |

### B10

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| B10.01 | 空结果正常 | case-b10-remaining |
| B10.02 | 非法过滤明确拒绝 | case-b10-remaining |
| B10.03 | 3 MiB 边界无静默截断且窄查询恢复 | case-b10-remaining |
| B10.04 | 候选及 draining 契约不公开 | case-b10-remaining |

### B11

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| B11.01 | POSIX 和 PowerShell 复制命令（引号/反斜杠/Unicode/嵌套） | case-cli-examples |
| B11.02 | params/data/type 原样到达 | case-cli-examples |
| B11.03 | --db 与 --config 各选对实例 | case-cli-examples |
| B11.04 | 帮助不执行 | case-cli-examples |

### C01

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| C01.01 | 三策略各走 request 与 send/wait | case-c01-remaining |
| C01.02 | 同一身份四阶段顺序与实际执行一致 | case-c01-remaining |
| C01.03 | 持久性按策略 | case-c01-remaining |

### C02

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| C02.01 | 重复目标按契约去重保序 | case-mixed-fanout |
| C02.02 | 各子唯一且同 logical_id | case-mixed-fanout |
| C02.03 | 合法/非法混合逐子结果与执行次数正确 | case-mixed-fanout |
| C02.04 | 三策略矩阵 | case-mixed-fanout |

### C03

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| C03.01 | 同来源同代际同正 seq 在途并发重提 | case-c03-remaining |
| C03.02 | 已完成后重提 | case-c03-remaining |
| C03.03 | 同 seq 变更请求 | case-c03-remaining |
| C03.04 | 均不得造新身份或新增业务执行，窗口内返回权威结果 | case-c03-remaining |
| C03.05 | CP01 完整接收/身份分配前后分别无伪受理且身份一致 | case-c03-remaining |

### C04

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| C04.01 | 2048 窗口及逐出前后 | case-c04-remaining |
| C04.02 | 空洞、倒退与高水位 | case-c04-remaining |
| C04.03 | Durable、Volatile 和混合组逐出后旧 seq 明确 stale，禁止重做 | case-c04-remaining |

### C05

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| C05.01 | Ephemeral 在途复用身份 | case-c05-remaining |
| C05.02 | 终态回收后同 seq 按其规则 | case-c05-remaining |
| C05.03 | seq=0 独立取证 | case-c05-remaining |
| C05.04 | 混合扇出子回收不连带篡改其他策略 | case-c05-remaining |

### C06

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| C06.01 | 不同域同 seq 互不去重 | case-c06-remaining |
| C06.02 | 同名新代际同 seq 独立 | case-c06-remaining |
| C06.03 | 新内核同 seq 历史 ID 不碰撞 | case-instance-identity |

### C07

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| C07.01 | Received/Started/Completed 逐阶段重复均无二次执行 | case-c07-remaining |
| C07.02 | 倒退、超前、非法状态分别拒绝 | case-c07-remaining |
| C07.03 | 已提交终态不可覆盖 | case-c07-remaining |

### C08

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| C08.01 | 不存在/未 Active/刚停止逐项前置拒绝 | case-c08-remaining |
| C08.02 | 无未来待投 | case-c08-remaining |
| C08.03 | 注册与注销竞态的合法请求只进绑定代际 | case-c08-remaining |

### C09

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| C09.01 | 已交付后源断开任务仍可完成 | case-source-detach |
| C09.02 | 新源代际不收旧终态 | case-source-detach |
| C09.03 | 已提交结果按 ledger 接口可查 | case-source-detach |

### C10

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| C10.01 | 自然故障前完整尾部回执保留 | case-terminal-drain |
| C10.02 | 部分尾帧不得当终态 | case-terminal-drain |
| C10.03 | 显式 stop/restart 的取消对照 | case-terminal-drain |
| C10.04 | 每 ID 只有一个终态 | case-terminal-drain |

### C11

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| C11.01 | 同时断源和目标后义务收敛 | case-c11-remaining |
| C11.02 | 自域控制不死锁 | case-domain-self-control |
| C11.03 | 并发对方控制不死锁且结果可归属 | case-c11-remaining |

### C12

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| C12.01 | Volatile/Ephemeral 不留持久业务记录 | case-ephemeral-backpressure |
| C12.02 | 跨代际不重放 | case-ephemeral-backpressure |
| C12.03 | Ephemeral 恢复空闲后身份槽不随总完成量增长 | case-ephemeral-backpressure |

### C13

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| C13.01 | 分片与合并、CRLF、合法 Unicode 逐项正确解析 | case-c13-remaining |
| C13.02 | 非法 UTF-8/JSON、超长无换行与合法边界逐项据协议拒绝或接收 | case-c13-remaining |
| C13.03 | 后继合法帧及其他域隔离，资源有界 | case-c13-remaining |

### D01

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| D01.01 | CP02 begin、账本写、信封写、索引写、commit 两侧逐点取证 | case-d01-remaining |
| D01.02 | 未提交前三件套均不留半状态 | case-d01-remaining |
| D01.03 | Sent 和交付不得早发 | case-d01-remaining |

### D02

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| D02.01 | 接收已提交但 Sent 未到源时宿主退出，重启审计明确失败/未知 | case-d02-remaining |
| D02.02 | 仅源断开对照不撤销合法已交付请求 | case-source-detach |

### D03

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| D03.01 | CP03 出口入队、首字节前、部分写、最后字节及 flush 后分别故障 | case-d03-remaining |
| D03.02 | 未 Received 不称业务成功 | case-d03-remaining |
| D03.03 | 旧记录不投新代际 | case-d03-remaining |

### D04

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| D04.01 | CP04 Received 与 Started 分开在写入、提交、发布两侧取证 | case-d04-remaining |
| D04.02 | 无回执领先账本 | case-d04-remaining |
| D04.03 | 恢复终态能区分已知与未知 | case-d04-remaining |

### D05

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| D05.01 | CP05 副作用前/中/后回包前分别以目标退出与宿主退出取证 | case-d05-remaining |
| D05.02 | 故障归因和未知真实 | case-d05-remaining |
| D05.03 | 独立副作用记录无重放 | case-d05-remaining |

### D06

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| D06.01 | CP06 覆盖验证、删除 live、删除 outbox、插 audit、commit 两侧的故障或截点 | case-d06-remaining |
| D06.02 | 未提交不发布成功 | case-d06-remaining |
| D06.03 | 已提交完整终态可查且不变 | case-d06-remaining |

### D07

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| D07.01 | CP07 已提交后入队、局部写、完整写、清理前后逐点检查 | case-d07-remaining |
| D07.02 | 载荷仍可权威查询 | case-d07-remaining |
| D07.03 | 旧待写收回且不主动补发新代际 | case-d07-remaining |

### D08

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| D08.01 | Started 且物理 outbox 存在后强杀 | case-transaction-cp08 |
| D08.02 | 第二次重启仍无重放 | case-transaction-cp08 |
| D08.03 | 有 audit 无 live 的孤立投递清除 | case-transaction-cp08 |
| D08.04 | 已提交审计保留 | case-transaction-cp08 |

### D09

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| D09.01 | CP08 坏行校验、旧 live 收敛、outbox 清理、commit 两侧分别注入失败 | case-transaction-cp08 |
| D09.02 | 二次退出与写故障分证 | case-transaction-cp08 |
| D09.03 | 依赖恢复后重复启动结果一致且无半恢复 | case-transaction-cp08 |

### D10

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| D10.01 | FULL、BUSY/LOCKED、IOERR、只读按接收/推进/终态矩阵 | case-d10-remaining |
| D10.02 | 未提交不发布 | case-d10-remaining |
| D10.03 | 故障反馈不依赖坏库 | case-d10-remaining |
| D10.04 | 既有历史完整且解除后新工作可推进 | case-d10-remaining |

### D11

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| D11.01 | 坏状态、坏 JSON、坏 frame、坏 priority、坏 delivery ID、索引损坏分项 | case-d11-remaining |
| D11.02 | 启动拒绝处理范围内坏行 | case-d11-remaining |
| D11.03 | 历史由 --check/按需发现 | case-d11-remaining |
| D11.04 | 不清空历史或正常对照 | case-d11-remaining |

### D12

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| D12.01 | 10万和100万历史分别按 message_id 与 logical_id 查询完整内容 | case-d12-remaining |
| D12.02 | 重启保留身份终态 | case-d12-remaining |
| D12.03 | 启动内存不随历史载荷线性增长 | case-d12-remaining |

### D13

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| D13.01 | 持久化故障加源回执不可达 | case-d13-remaining |
| D13.02 | 同会话重提无伪成功 | case-d13-remaining |
| D13.03 | 重启后区分本地反馈与可追溯审计 | case-d13-remaining |

### D14

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| D14.01 | 竞争时仅一所有者 | case-db-owner-race |
| D14.02 | 首实例异常后多方重启也只一方恢复写入 | case-db-owner-race |
| D14.03 | 原始审计、恢复痕迹与独立 OS 所有权一致 | case-db-owner-race |

### E01

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| E01.01 | 1/10 读速和完全停读分别取证 | case-e01-remaining |
| E01.02 | Durable 真实溢出内存 | case-e01-remaining |
| E01.03 | 恢复后按投递规则交付 | case-e01-remaining |
| E01.04 | RSS 不复制总负载 | case-e01-remaining |
| E01.05 | 无关域能回包 | case-e01-remaining |

### E02

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| E02.01 | Volatile、Ephemeral 分别慢读溢出到临时文件 | case-ephemeral-backpressure |
| E02.02 | 窗口不是杀域理由 | case-ephemeral-backpressure |
| E02.03 | 业务审计不升级 | case-ephemeral-backpressure |
| E02.04 | CP15 临时帧写入、送达、删除、代际关闭各边界分别无跨代际及资源残留 | case-ephemeral-backpressure |

### E03

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| E03.01 | 12 MiB 非分页完整响应 | case-e03-remaining |
| E03.02 | 非观察积压 1500 界前/界上/界后 | case-e03-remaining |
| E03.03 | 并发观察饱和只丢允许副本 | case-e03-remaining |
| E03.04 | 目标存活且旁路健康 | case-e03-remaining |

### E04

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| E04.01 | 控制出口饱和时回执优先、有界且业务无全局阻塞 | case-e04-remaining |
| E04.02 | 持久卷和临时卷分别耗尽、解除 | case-e04-remaining |
| E04.03 | 未持久化不报成功 | case-e04-remaining |

### E05

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| E05.01 | 慢读/停读各与 stop、异常退出交叉 | case-e05-remaining |
| E05.02 | 旧队列与临时文件释放 | case-e05-remaining |
| E05.03 | 新同名代际不接旧投递 | case-e05-remaining |

### E06

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| E06.01 | 源停止读与 SDK 停消费分别施压 | case-e06-remaining |
| E06.02 | 未 forget 的已知结果仍归调用者 | case-e06-remaining |
| E06.03 | 断开后内核与 SDK 分别按约定回收 | case-e06-remaining |

### E07

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| E07.01 | 长 handler、同步卡死、CPU 压力、异常洪泛组合 | case-e07-remaining |
| E07.02 | 无关查询/调用/生命周期可推进 | case-e07-remaining |
| E07.03 | 业务耗时不冒充内核 SLA | case-e07-remaining |

### E08

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| E08.01 | 持长写锁、长分页、日志导入分别及并发 | case-e08-remaining |
| E08.02 | 探针量化无关路由推进 | case-e08-remaining |
| E08.03 | 允许的同源/分页串行单列 | case-e08-remaining |

### E09

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| E09.01 | FD、句柄、线程、域数分别到实际边界 | case-e09-remaining |
| E09.02 | 不足明确拒绝 | case-e09-remaining |
| E09.03 | 既有域不被牵连 | case-e09-remaining |
| E09.04 | 释放后能接入 | case-e09-remaining |

### E10

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| E10.01 | 1万/10万/100万逐轮负载 | case-e10-remaining |
| E10.02 | 每轮排空后核对在途/临时帧/订阅/进程 | case-e10-remaining |
| E10.03 | 再负载可用 | case-e10-remaining |
| E10.04 | 历史合法增长单列 | case-e10-remaining |

### F01

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| F01.01 | 新建及读取存在/不存在 | case-f01-remaining |
| F01.02 | 重复插入不误覆盖与 upsert | case-f01-remaining |
| F01.03 | patch 与整替 | case-f01-remaining |
| F01.04 | 删除已存在及不存在 | case-f01-remaining |
| F01.05 | 合法 null 对照 | case-f01-remaining |
| F01.06 | 每次结果以独立 map 核对 | case-f01-remaining |

### F02

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| F02.01 | 跨域查合法 | case-f02-remaining |
| F02.02 | 跨域 insert/update/delete 分别拒绝且目标数据物理不变 | case-f02-remaining |
| F02.03 | 本域同项正对照 | case-f02-remaining |

### F03

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| F03.01 | 相同记录并发更新不丢合规补丁 | case-f03-remaining |
| F03.02 | 不同记录与不同域同 ID 隔离 | case-f03-remaining |
| F03.03 | 并发读取不见半写 | case-f03-remaining |
| F03.04 | 完整数据不假设跨操作事务 | case-f03-remaining |

### F04

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| F04.01 | 区分缺失/null、布尔/整数/浮点、对象/数组各类型 | case-storage-filter-and-index |
| F04.02 | Unicode 和含点等字面键 | case-storage-filter-and-index |
| F04.03 | data/params 两列命中 | case-storage-filter-and-index |
| F04.04 | 多键交集与过滤后 limit | case-storage-filter-and-index |
| F04.05 | 索引前后相同 | case-storage-filter-and-index |

### F05

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| F05.01 | 无索引、建好、删除、另一列新见字段四态查询一致 | case-storage-filter-and-index |
| F05.02 | 登记与索引独立核对 | case-storage-filter-and-index |
| F05.03 | 维护中止不丢字段且重试完成 | case-f05-remaining |

### F06

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| F06.01 | CP12 数据写、登记写、commit 前后分别失败 | case-f06-remaining |
| F06.02 | 数据与登记原子 | case-f06-remaining |
| F06.03 | 索引构建失败不损坏记录 | case-f06-remaining |
| F06.04 | 模拟介质恢复后查询可用 | case-f06-remaining |

### F07

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| F07.01 | created_at/updated_at 和 data/params 中 integer/string 双向排列 | case-storage-sort-all |
| F07.02 | 重复排序值 record_id tie-break | case-storage-sort-all |
| F07.03 | 逐页与稳定集合独立排序比较 | case-storage-sort-all |
| F07.04 | count/has_more/cursor 按末页边界 | case-storage-sort-all |

### F08

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| F08.01 | limit 1/2000 正对照与 0/2001 拒绝 | case-storage-row-budget |
| F08.02 | 2 MiB 独立字节上限（含游标） | case-storage-byte-budget |
| F08.03 | 页内剩余条目不得跳过 | case-storage-row-budget, case-storage-byte-budget |
| F08.04 | 单条超限 resource_exhausted，无虚假末页 | case-storage-byte-budget |

### F09

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| F09.01 | 损坏和篡改游标拒绝 | case-f09-remaining |
| F09.02 | 换域/过滤/排序/独立库逐项拒绝 | case-f09-remaining |
| F09.03 | 同库重启继续 | case-f09-remaining |
| F09.04 | 完整同身份副本继续 | case-f09-remaining |

### F10

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| F10.01 | 页间 insert/delete/change sort/改过滤成员按键集新视图判定 | case-storage-keyset-live |
| F10.02 | 同一游标变化 limit | case-storage-keyset-live |
| F10.03 | 并发写期间单页一致 | case-storage-keyset-live |
| F10.04 | 允许移动跨边界带来的重见或漏见 | case-storage-keyset-live |

### F11

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| F11.01 | 坏 params 与坏 data 分别查询/维护失败 | case-storage-stored-json |
| F11.02 | 坏 data patch 失败且物理不改 | case-storage-stored-json |
| F11.03 | 合法 null 对照 | case-storage-stored-json |
| F11.04 | 显式替换遵守契约且维护重试可恢复 | case-storage-stored-json |

### F12

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| F12.01 | 待处理 64 界前/界上/界后及处理后复用 | case-f12-remaining |
| F12.02 | 提示有界 | case-f12-remaining |
| F12.03 | 缺索引时稀疏匹配仍正确 | case-f12-remaining |
| F12.04 | 深层分页按预先声明规模量测 | case-f12-remaining |

### G01

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| G01.01 | 各 SDK 0/小/8MiB/256MiB 正常创建读回哈希 | case-python-node-object-close, case-rust-object-adopt |
| G01.02 | get/list size/type/path 对照 | case-python-node-object-close, case-rust-object-adopt |
| G01.03 | 覆盖保留物理身份 | case-python-node-object-close, case-rust-object-adopt |
| G01.04 | delete 重复幂等 | case-python-node-object-close, case-rust-object-adopt |

### G02

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| G02.01 | Python 与 Node 正常 close 归档且此前未发布 | case-python-node-object-close |
| G02.02 | Rust 显式 staging 后 put 才发布 | case-rust-object-adopt |
| G02.03 | Rust 未 put Drop 不发表 | case-rust-object-adopt |
| G02.04 | 语言入口差异明示 | case-python-node-object-close, case-rust-object-adopt |

### G03

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| G03.01 | A 创建后 B 跨域 get/list/delete 各按契约 | case-g03-remaining |
| G03.02 | 归属写入拒绝非所有者并保留原数据 | case-g03-remaining |
| G03.03 | owner 自身写正对照 | case-g03-remaining |

### G04

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| G04.01 | 合法规范化与特殊字符按契约 | case-g04-remaining |
| G04.02 | 非法路径拒绝且无域根外效果 | case-g04-remaining |
| G04.03 | 同名不同 owner 隔离 | case-cross-sdk-object-ref |
| G04.04 | 重复覆盖稳定 | case-g04-remaining |

### G05

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| G05.01 | CP14 暂存写失败和半写、close 前退出、索引 commit 前/后退出分别取证 | case-g05-remaining |
| G05.02 | 未完成不报成功 | case-g05-remaining |
| G05.03 | 无未索引域根文件 | case-g05-remaining |
| G05.04 | 报告暂存残留而不删业务对象 | case-g05-remaining |

### G06

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| G06.01 | rename/stat/unlink 故障逐项 | case-g06-remaining |
| G06.02 | 缺物理文件、卷满、权限拒绝逐项并恢复 | case-g06-remaining |
| G06.03 | 保留已索引但缺文件的契约边界 | case-g06-remaining |
| G06.04 | 无未索引域根文件或伪成功 | case-g06-remaining |

### G07

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| G07.01 | put 后分别重启域和宿主仍可 get/list 且字节一致 | case-g07-remaining |
| G07.02 | detach 与历史消息清理不删文件 | case-g07-remaining |
| G07.03 | 虚拟时间/长期观察按无隐式 TTL 约定 | case-g07-remaining |

### G08

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| G08.01 | 三 SDK 按各自入口互发引用 | case-cross-sdk-object-ref |
| G08.02 | 至少大样本证明传引用而非内容 | case-cross-sdk-object-ref |
| G08.03 | 同路径不同 owner 不串 | case-cross-sdk-object-ref |
| G08.04 | Rust 显式解析与自动解码区分 | case-cross-sdk-object-ref |

### G09

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| G09.01 | 未知 put 不默认重发 | case-g09-remaining |
| G09.02 | 保留调用者 staging 后读权威索引 | case-g09-remaining |
| G09.03 | 同路径并发 put/get/delete 逐个拟合合法结果，未约定标 SPEC_GAP | case-g09-remaining |
| G09.04 | 无未索引域根文件 | case-g09-remaining |

### H01

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| H01.01 | 结构化、stdout/stderr、console_only/ephemeral 的多域并发真实归因 | case-h01-remaining |
| H01.02 | 普通持久和实时副本对照 | case-h01-remaining |
| H01.03 | 非入库两模式不持久 | case-h01-remaining |

### H02

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| H02.01 | 主库写锁期间至少 12500 条普通日志确认进入独立 WAL | case-log-spool-lock |
| H02.02 | 解锁并按可用入口 flush/轮询 | case-log-spool-lock |
| H02.03 | 逐 ID 无漏无重 | case-log-spool-lock |

### H03

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| H03.01 | CP13 缓冲 commit、导入、游标、清缓冲两侧各用崩溃/写故障取证 | case-h03-remaining |
| H03.02 | 确认为持久后才承诺 | case-h03-remaining |
| H03.03 | 游标与导入原子 | case-h03-remaining |
| H03.04 | flush 反馈真实 | case-h03-remaining |

### H04

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| H04.01 | 缓冲卷满、主库不可写、flush 超时各报告健康与失败 | case-h04-remaining |
| H04.02 | 解除后已确认且介质可读日志完整导入 | case-h04-remaining |

### H05

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| H05.01 | before_id 顺序及 1..2000 独立边界 | case-h05-remaining |
| H05.02 | 改过滤与并发追加不污染旧页 | case-h05-remaining |
| H05.03 | 只返回已导入项 | case-log-spool-lock |
| H05.04 | 2 MiB 及单条超限不跳过 | case-h05-remaining |

### H06

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| H06.01 | running/completed/failed/cancelled 及非法状态逐项 | case-h06-remaining |
| H06.02 | state 优先于 done | case-h06-remaining |
| H06.03 | 终态标记与 frac 正确、清活动项 | case-h06-remaining |
| H06.04 | 同 key 多域和代际 | case-h06-remaining |
| H06.05 | 退出/滚动不误清新条目 | case-h06-remaining |
| H06.06 | 不写历史且缺项不证成功 | case-h06-remaining |

### H07

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| H07.01 | 四流订阅与取消各验，callback 先后注册 | case-h07-remaining |
| H07.02 | 正常系统推流不发业务回执 | case-h07-remaining |
| H07.03 | 同名业务独立四阶段 | case-h07-remaining |
| H07.04 | 退出解除订阅 | case-h07-remaining |

### H08

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| H08.01 | 慢/停读、大事件、高频遥测和通知分别加业务负载 | case-observer-overload |
| H08.02 | 允许实时缺口但丢弃可观测 | case-observer-overload |
| H08.03 | 业务无永久阻塞 | case-observer-overload |
| H08.04 | 观察不升级持久 | case-h08-remaining |

### H09

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| H09.01 | 大历史反复 QueryObserver 与 QueryRuntime/其他只读查询 | case-bounded-observer-query |
| H09.02 | 仅调用者收到结果 | case-bounded-observer-query |
| H09.03 | 有界观察元数据，无内容放大或持久堆积 | case-bounded-observer-query |

### H10

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| H10.01 | 初始镜像 | case-progressive-observer |
| H10.02 | 注册、停止、故障、重启、滚动成功与失败分别 | case-progressive-observer |
| H10.03 | 失败保留旧镜像 | case-progressive-observer |
| H10.04 | 旧迟到状态不回退 | case-progressive-observer |
| H10.05 | 查询与流最后一致 | case-progressive-observer |

### H11

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| H11.01 | 饱和时多次切换 | case-observer-overload |
| H11.02 | 恢复读取观察最新镜像收敛 | case-observer-overload |
| H11.03 | 重启换 stream_id/新基线 | case-progressive-observer, case-observer-overload |
| H11.04 | 历史缺口允许且非要求补发 | case-observer-overload |

### H12

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| H12.01 | 同实例差分和速率按定义，非 sent−terminal 或事件数 | case-h12-remaining |
| H12.02 | 重启计数新基线 | case-progressive-observer |
| H12.03 | 发生观察丢失时仍按口径 | case-h12-remaining |
| H12.04 | 非原子诊断限制明确 | case-h12-remaining |

### H13

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| H13.01 | Telemetry 自定义与保留类型分别 | case-h13-remaining |
| H13.02 | Notify 原始 data/severity/params 保持与审计 | case-h13-remaining |
| H13.03 | 来源可信 | case-h13-remaining |
| H13.04 | 断开订阅者，不把受理当已送/已读 | case-h13-remaining |

### H14

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| H14.01 | message_id/target/source_domain 单项及组合 | case-bounded-observer-query |
| H14.02 | 默认100/上限1000 | case-bounded-observer-query |
| H14.03 | Node snake_case 正例与 camelCase 对照 | case-bounded-observer-query |
| H14.04 | 仅窗口事实，不递归放大且缺阶段不判定业务结果 | case-bounded-observer-query |

### J01

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| J01.01 | Start/Stop/Restart/Update/attach/detach 正常转换各验 | case-j01-remaining |
| J01.02 | 不存在域不误创建 | case-j01-remaining |
| J01.03 | 重复操作的结果明确 | case-j01-remaining |
| J01.04 | 重复 attach 不更换旧代际 | case-j01-remaining |

### J02

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| J02.01 | 入口不存在、秒退、半连接、注册错、on_start 错、不 Ready 各单独 | case-j02-remaining |
| J02.02 | 候选不发布 | case-j02-remaining |
| J02.03 | 旧域继续 | case-j02-remaining |
| J02.04 | 无泄漏端点/PID | case-j02-remaining |

### J03

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| J03.01 | 注册后 Ready 延迟前后持续调用 | case-rolling-contract |
| J03.02 | 候选目录不提前出现 | case-rolling-contract |
| J03.03 | 就绪后新路由/契约正确 | case-rolling-contract |
| J03.04 | 旧在途按规则结束 | case-rolling-contract |

### J04

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| J04.01 | 注册后、ready 前、切换前和切换后故障分别 | case-j04-remaining |
| J04.02 | 连续成功/失败滚动 | case-j04-remaining |
| J04.03 | 真实提交代际与收到消息匹配，无错代投递 | case-j04-remaining |

### J05

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| J05.01 | 文件装配无显式 spec 时重读 | case-j05-remaining |
| J05.02 | 删除域、不可读、无效文件或新规格各拒绝并保留旧实例 | case-j05-remaining |

### J06

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| J06.01 | 动态域无 spec 时用已保存规格 | case-j06-remaining |
| J06.02 | 零域宿主不读启动文件 | case-j06-remaining |
| J06.03 | 显式 spec 优先且非法拒绝 | case-j06-remaining |

### J07

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| J07.01 | stop/restart/update/detach 同域组合可串行化 | case-j07-remaining |
| J07.02 | 跨域互不阻塞 | case-j07-remaining |
| J07.03 | 域内自控制收敛 | case-domain-self-control |
| J07.04 | 不重复启动或清错代际 | case-j07-remaining |

### J08

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| J08.01 | kill/wait/join 延迟槽位保留直到真实回收 | case-j08-remaining |
| J08.02 | OS Interrupted 重试 | case-j08-remaining |
| J08.03 | 其他 wait 错误不重复启动 | case-j08-remaining |
| J08.04 | 查询不等待回收锁 | case-j08-remaining |

### J09

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| J09.01 | IPC EOF、发送失败、自然退出分别 | case-terminal-drain |
| J09.02 | 完整尾帧按规则先排空 | case-terminal-drain |
| J09.03 | 剩余义务终结，PID 和端点清理 | case-terminal-drain |

### J10

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| J10.01 | auto_restart 开关 | case-j10-remaining |
| J10.02 | 最大重启次数、延迟和循环统计 | case-j10-remaining |
| J10.03 | 显式停止期间不重启，错误状态可查 | case-j10-remaining |

### J11

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| J11.01 | 正常关闭与 Drop 分别 | case-j11-remaining |
| J11.02 | 关闭序态后拒新生命周期 | case-j11-remaining |
| J11.03 | 后台任务和引用不阻止回收 | case-j11-remaining |
| J11.04 | 跨平台 PID/句柄按承诺 | case-j11-remaining |

### J12

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| J12.01 | Linux 同原始组后代及 SIGSTOP 后代清理 | case-j12-remaining |
| J12.02 | 守护初始化失败不准入 | case-j12-remaining |
| J12.03 | Windows Job Object 自身机制同等验收 | case-j12-remaining |
| J12.04 | 脱管组不承诺 | case-j12-remaining |

### J13

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| J13.01 | macOS 主动停域保留原规范原子（本轮 OUT_OF_SCOPE） | case-j13-remaining |
| J13.02 | Windows windows_job=false 标注不保证 | case-j13-remaining |
| J13.03 | Linux 已离组后代限制实证或按契约标不适用 | case-j13-remaining |

### J14

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| J14.01 | 1000 轮 attach/update/detach 与混合失败 | case-j14-remaining |
| J14.02 | 空闲时无残余路由/PID/监听/观察条目 | case-j14-remaining |
| J14.03 | 资源趋势无轮次线性增长 | case-j14-remaining |

### K01

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| K01.01 | 多域真实 TCP 双端口 | case-k01-remaining |
| K01.02 | 外部监听与内部 loopback 分开 | case-k01-remaining |
| K01.03 | 未就绪不报 active，切换后连到对应代际 | case-k01-remaining |

### K02

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| K02.01 | 公口冲突、重名、非法地址/端口、运行中增删/改绑各拒绝并保留旧流量 | case-k02-remaining |
| K02.02 | 内部口不是公口 | case-k02-remaining |

### K03

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| K03.01 | 真短连接与长连接随滚动 | case-k03-remaining |
| K03.02 | 新连新代际，已连仍旧代际，最长 30s 排空边界 | case-k03-remaining |
| K03.03 | 不声称会话迁移 | case-k03-remaining |

### K04

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| K04.01 | 多口部分故障和候选退出分别受控 | case-k04-remaining |
| K04.02 | 真实 TCP 回退与状态比对 | case-k04-remaining |
| K04.03 | 只断言文档保证的跨端口一致性 | case-k04-remaining |

### K05

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| K05.01 | relay 异常退出但后端不变 | case-k05-remaining |
| K05.02 | 新连接恢复当前代际 | case-k05-remaining |
| K05.03 | 旧连接可断 | case-k05-remaining |
| K05.04 | 拓扑不是健康探针 | case-k05-remaining |

### K06

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| K06.01 | stop/restart/detach/宿主退出分别核对 | case-k06-remaining |
| K06.02 | 无后端新连关闭 | case-k06-remaining |
| K06.03 | Stop 保留绑定，Detach/退出真可重绑 | case-k06-remaining |
| K06.04 | 再接入恢复流量 | case-k06-remaining |

### K07

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| K07.01 | 无/错误 token、缺 hello、正确握手分别 | case-k07-remaining |
| K07.02 | 第二连接竞争及重连 | case-k07-remaining |
| K07.03 | 域业务继续 | case-k07-remaining |
| K07.04 | 控制面不要求四阶段 | case-k07-remaining |

### K08

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| K08.01 | 4 MiB 低于/等于/超过 | case-k08-remaining |
| K08.02 | 坏 JSON、无换行超限、未知 op、错误 spec/ID 分项 | case-k08-remaining |
| K08.03 | 明确保持或关连接 | case-k08-remaining |
| K08.04 | 业务不受影响 | case-k08-remaining |

### K09

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| K09.01 | CLI/已启用 HTTP 正常入口 | case-k09-remaining |
| K09.02 | 非法目标、类型、请求和结果各对照原生 | case-k09-remaining |
| K09.03 | 客户端断开不自动取消 | case-k09-remaining |
| K09.04 | 无契约绕行 | case-k09-remaining |

### K10

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| K10.01 | 多实例 CLI 和错误 DB/config、缺控制端点分别 | case-instance-identity |
| K10.02 | 并发 update 和查询 | case-k10-remaining |
| K10.03 | 不串实例，不泄漏权限外数据，无隐式重试 | case-k10-remaining |

### L01

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| L01.01 | 3×3 源到目标 SDK | case-l01-remaining |
| L01.02 | 正常/扇出/失败各适用三策略 | case-l01-remaining |
| L01.03 | wire 身份和行为一致，不拿异常类名当契约 | case-l01-remaining |

### L02

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| L02.01 | 本地 timeout 和 cancel 各在提交前/提交后未获 ID/已获 ID/终态前后 | case-l02-remaining |
| L02.02 | 不自动重发或伪造内核终态 | case-l02-remaining |
| L02.03 | 语言 submitted 语义分证 | case-l02-remaining |

### L03

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| L03.01 | request 槽与 send/wait 槽各自所有权 | case-l03-remaining |
| L03.02 | 并发等待、超时再等、forget 有等待者、消费失败终态逐项 | case-l03-remaining |
| L03.03 | 无非预期残槽 | case-l03-remaining |

### L04

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| L04.01 | 迟到初始回执、孤儿容量4096 前/上/后、未匹配回执、未知状态、坏帧分别 | case-l04-remaining |
| L04.02 | 关联不串新请求且容量有界、问题可观测 | case-l04-remaining |

### L05

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| L05.01 | shutdown/EOF/读失败/写失败分别 | case-l05-remaining |
| L05.02 | 关闭后 send/request 清楚拒绝 | case-l05-remaining |
| L05.03 | 本地 wait 不永挂 | case-l05-remaining |
| L05.04 | 不冒充权威结果 | case-l05-remaining |

### L06

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| L06.01 | 无显式超时的长调用不意外失败 | case-l06-remaining |
| L06.02 | 短 timeout 放弃等待不阻断目标 | case-l06-remaining |
| L06.03 | 恢复后的已知权威结果按契约消费 | case-l06-remaining |

### L07

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| L07.01 | 大量/慢同步/异常回调分别 | case-l07-remaining |
| L07.02 | 日志/观察订阅与启动退出钩子结合 | case-l07-remaining |
| L07.03 | 不承诺自动恢复 | case-l07-remaining |
| L07.04 | 取消或退出无额外资源泄漏 | case-l07-remaining |

### L08

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| L08.01 | wheel/tgz/crate 真实安装启动，不用源码冒充 | case-l08-remaining |
| L08.02 | 文档样例匹配版本 | case-l08-remaining |
| L08.03 | 旧版/不兼容拒绝 | case-l08-remaining |
| L08.04 | 滚动保留原域 | case-l08-remaining |

### M01

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| M01.01 | Durable/慢读/主库锁/观察饱和同场叠加并记录重叠 | case-m01-remaining |
| M01.02 | 所有安全不变量 | case-m01-remaining |
| M01.03 | 独立无关域活性 | case-m01-remaining |

### M02

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| M02.01 | 滚动+跨语言并发+迟到旧回执+候选失败同场 | case-m02-remaining |
| M02.02 | 实际代际路由和契约绑定 | case-m02-remaining |
| M02.03 | 终态与失败回退或成功切换一致 | case-m02-remaining |

### M03

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| M03.01 | 日志导入、C4 写入、终态提交同场遇宿主异常退出 | case-m03-remaining |
| M03.02 | 分别判别各自提交边界 | case-m03-remaining |
| M03.03 | 不得宣称全局事务 | case-m03-remaining |

### M04

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| M04.01 | 受控卷满叠加业务写、临时溢出、日志缓冲和进程退出 | case-m04-remaining |
| M04.02 | 不假成功、不丢已确认且介质完好数据 | case-m04-remaining |
| M04.03 | 空间恢复后可续 | case-m04-remaining |

### M05

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| M05.01 | 源/目标断开与多次内核重启交错 | case-m05-remaining |
| M05.02 | 多域三策略 | case-m05-remaining |
| M05.03 | 参考模型终态收敛，旧信封不重放、无孤立条目 | case-m05-remaining |

### M06

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| M06.01 | 随机合法调用/存储/生命周期/订阅/文件序列保存种子 | case-m06-remaining |
| M06.02 | 每轮叠单故障 | case-m06-remaining |
| M06.03 | 参考模型、执行账本与资源三份证据一致 | case-m06-remaining |

### M07

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| M07.01 | 双/三故障高风险组合 | case-m07-remaining |
| M07.02 | 恢复中再失败 | case-m07-remaining |
| M07.03 | 依赖恢复后收敛 | case-m07-remaining |
| M07.04 | 反例参数与种子可复核 | case-m07-remaining |

### M08

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| M08.01 | CPU 配额、调度压力、短暂停顿、墙钟前后跳、同时间戳及高并发长历史按矩阵运行 | case-m08-remaining |
| M08.02 | 身份无冲突且排序不误 | case-m08-remaining |
| M08.03 | 资源有界 | case-m08-remaining |

### M09

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| M09.01 | 可控 VM 强制断电并恢复镜像，与 SIGKILL 两种证据分开 | case-m09-remaining |
| M09.02 | 记录文件系统与缓存条件 | case-m09-remaining |
| M09.03 | 只验承诺的 SQLite 持久事实，不把 C4 未验性质当保证 | case-m09-remaining |

### M10

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| M10.01 | 两目标平台各 72h 连续，负载/随机故障/周期排空有据 | case-m10-remaining |
| M10.02 | 不永久悬挂，无契约硬违约 | case-m10-remaining |
| M10.03 | 资源按 §7 门槛 | case-m10-remaining |
| M10.04 | 未过 G2 明示阻塞 | case-m10-remaining |

### M11

| 原子 ID | 必须看到的结果 | 用例 ID |
|---|---|---|
| M11.01 | 固定候选隔离应用 30 天连续，换代/重启/恢复正对照 | case-m11-remaining |
| M11.02 | 资源趋势区别历史和泄漏，按 §7 | case-m11-remaining |
| M11.03 | 未过 G3 明示阻塞 | case-m11-remaining |


## 等价要求登记

- C06.03 → A10.03：新宿主重启/独立实例重用 seq 时，以内核实例标识和持久 ID 核对不碰撞。
- J03.02 → B08.02：候选注册后仍未 Ready，检查目录不公开候选；就绪才允许切换。
- D02.02 → C09.01：同一因果对照：仅源断开而宿主存活，目标已收的合法任务继续完成。
- J09.02 → C10.01：自然故障后的完整尾部回执排空后才完成收敛，按收敛前账本与独立执行对照。
- J07.03 → C11.02：自域发起生命周期控制不会把自身锁死，以控制响应和真实 PID/路由作判据。
