# 既有测试证据索引（复核中）

每行说明该模块的断言可能承接哪些原子项、实际变体边界及已经找回的运行。
**运行 PASS 不是原子 PASS。** 只有断言、切点、匹配候选与源码以及独立结果都校准，才能将具体变体记为已验。此表不自动提升任何判据。
优先级：同候选同源码可进一步逐断言复核；旧候选或不同源码只保留为历史对照；找不到运行不是失败。
原始文件私有。机器可读索引保留制品、源码、manifest 和结果指纹，不包含诊断文本、路径或结果载荷。

| 模块 | 原子项候选 | 实际断言边界与不足 | 保留运行 |
|---|---|---|---|
| [admission](../scenarios/cases/admission.py) | B05.01, B05.04, B06.02, B06.03, C08.01 | 非法请求、错误结构和异常与合法对照；仅命中该 fixture 的入口与目标。不是完整输入类型或代际竞态。 | other_build:PASS×1 |
| [boot_file_update_specs](../scenarios/cases/boot_file_update_specs.py) | J05.01, J05.02 | 合法配置重读并进入新实例；删除域、缺文件、坏 JSON 保留原实例。未覆盖所有文件系统错误。 | candidate_source_differs:INFRA_ERROR×1, matching_candidate_source:PASS×2 |
| [candidate_startup_rejections](../scenarios/cases/candidate_startup_rejections.py) | J02.01, J02.02, J02.03, J02.04 | 五种启动失败；候选不发布、原实例可用、测试候选 PID 消失。未测半连接。 | matching_candidate_source:PASS×2 |
| [cli_example_roundtrip](../scenarios/cases/cli_example_roundtrip.py) | B11.01, B11.02, B11.03, B11.04 | shell 复制命令、引号反斜杠 Unicode 嵌套、DB/config 实例和示例不执行。限定已实测 shell 版本。 | candidate_source_differs:FAIL×1, candidate_source_differs:PASS×1, matching_candidate_source:PASS×2 |
| [concurrent_supervisor_update_stop](../scenarios/cases/concurrent_supervisor_update_stop.py) | J07.01, J07.02, J07.04 | 门控同域 update→stop、不同域 stop 同时推进；路由与 PID 核对。不证明其他组合或自控。 | matching_candidate_source:PASS×2 |
| [constitution_static_source_checks](../scenarios/cases/constitution_static_source_checks.py) | A07.01, A07.02, A07.03 | 14 个受控静态正反样例、三种源码类型和明确豁免。无动态或间接扫描结论。 | matching_candidate_source:PASS×2 |
| [control_auth](../scenarios/cases/control_auth.py) | K07.01, K07.03 | 本机无 hello、错误 token、合法请求和既有领域列表。未覆盖第二连接竞争矩阵。 | other_build:INFRA_ERROR×1, other_build:PASS×2 |
| [corrupt_outbox](../scenarios/cases/corrupt_outbox.py) | D11.01, D11.02, D11.04 | 已知坏 outbox 项，启动前后只读快照原值保持。未覆盖其他坏列或坏索引。 | other_build:PASS×1 |
| [crash](../scenarios/cases/crash.py) | D05.02, D05.03, D08.01, D08.02, D08.04 | Started 留 outbox 后强杀，连续恢复两次；原执行一次、失败未知、审计保留。不证明其他切点、独立孤儿形态或掉电。 | candidate_source_differs:PASS×2, other_build:FAIL×1, other_build:PASS×1 |
| [database_owner_race](../scenarios/cases/database_owner_race.py) | A09.01, A09.03, D14.01, D14.02, D14.03 | 同库竞争后唯一健康者；恢复时再次竞争，消息、审计与库一致。独立维护覆盖另验。 | candidate_source_differs:PASS×1 |
| [delivery_policy_trajectories](../scenarios/cases/delivery_policy_trajectories.py) | C01.01, C01.02, C01.03, C12.01 | Python 三策略含成功、业务失败、目标缺失，身份/阶段与独立 SQL。未证明其他 SDK、回收长期趋势。 | candidate_source_differs:PASS×1, matching_candidate_source:PASS×2 |
| [domain_terminal_transport_drain](../scenarios/cases/domain_terminal_transport_drain.py) | C10.01, C10.04, J09.01, J09.02, J09.03 | 自然退出/进程仍存活主动 EOF，完整成功尾包持久，另有 Started 明确失败。未测坏尾帧、发送失败和显式 stop 对照。 | candidate_source_differs:FAIL×1, matching_candidate_source:PASS×2 |
| [durable_backpressure](../scenarios/cases/durable_backpressure.py) | E01.02, E01.03 | 受控慢读异常积压、恢复后恒等核对；实际存储/队列独立证据需对照报告。不能从短测推 RSS 公式或全部负载轴。 | candidate_source_differs:PASS×1, other_build:PASS×1 |
| [durable_received_update_abort](../scenarios/cases/durable_received_update_abort.py) | D04.01, D04.02 | Received SQL 更新中止；记录和回执不前推。不是 COMMIT 或发布后的强杀。 | candidate_source_differs:PASS×1 |
| [durable_started_update_abort](../scenarios/cases/durable_started_update_abort.py) | D04.01, D04.02 | Started SQL 更新中止；记录和回执不前推。不是 COMMIT 或发布后的强杀。 | candidate_source_differs:PASS×1 |
| [dynamic_update_spec_sources](../scenarios/cases/dynamic_update_spec_sources.py) | J06.01, J06.02, J06.03 | 动态无 spec、零域入口、显式规格及实际代际结果。未模拟全部损坏配置。 | matching_candidate_source:PASS×2 |
| [empty_boot_attach](../scenarios/cases/empty_boot_attach.py) | A01.02, A01.04 | 零域后动态 Python 接入，真实运行与存储。未核验发行包与 C4 根登记全部条件。 | candidate_source_differs:PASS×2 |
| [handler_discovery_views](../scenarios/cases/handler_discovery_views.py) | B09.01, B09.02, B09.03, B09.04, B10.01, B10.02 | SDK 与 CLI 的视图、筛选、候选之外的在线发现与示例不执行。未覆盖所有直接入口、3MiB 和 draining。 | matching_candidate_source:PASS×2 |
| [instance_isolation](../scenarios/cases/instance_isolation.py) | A10.01, A10.02, A10.03 | 同域名绑定两库两入口，消息 ID、SQL、执行轨迹互不串。没有证明每种端口拓扑或强制同 seq。 | other_build:PASS×1 |
| [invalid_attach](../scenarios/cases/invalid_attach.py) | A02.03, A02.05, A03.01, J01.04, K08.04 | 可见配置错误和重复接入均返回明确错误，旧 PID 和原调用保持。未覆盖所有门禁/竞争。 | other_build:PASS×1 |
| [load](../scenarios/cases/load.py) | C01.02 | 独立回执、执行 ID及审计核对正常多条请求。不是全部策略/SDK/长稳。 | other_build:PASS×1 |
| [log_history_byte_budget](../scenarios/cases/log_history_byte_budget.py) | H05.04 | 含 2MiB 预算的两页、单条超预算和缩窄查询对照。未测独立行数 2000。 | matching_candidate_source:PASS×2 |
| [log_history_cursors](../scenarios/cases/log_history_cursors.py) | H05.01, H05.02 | 1/3 条页，追加后旧游标只走原范围，刷新出现新增。未测 2000 行或所有过滤修改。 | candidate_source_differs:FAIL×1, matching_candidate_source:PASS×2 |
| [log_mode_isolation](../scenarios/cases/log_mode_isolation.py) | H01.01, H01.02, H01.03 | 两域普通日志和 stdout/stderr 归因；ephemeral 仅实时、console-only 不入两通道。未证非 headless 控制台显示。 | candidate_source_differs:FAIL×1, candidate_source_differs:PASS×2, matching_candidate_source:PASS×2 |
| [log_spool_import_cutpoints](../scenarios/cases/log_spool_import_cutpoints.py) | H03.01, H03.03 | 游标提交与清除缓冲处 SQL 语句故障，事务回滚/进度只推进一次。不是进程或电源异常。 | matching_candidate_source:PASS×2 |
| [log_spool_locked_database](../scenarios/cases/log_spool_locked_database.py) | H02.01, H02.02, H02.03, H05.03 | 主库锁期间 12500 项在独立 WAL；解除锁后 SDK 内容逐项无重。无公开 flush RPC，不是性能门槛。 | candidate_source_differs:INFRA_ERROR×1, candidate_source_differs:PASS×1, matching_candidate_source:PASS×2 |
| [message_admission_contract](../scenarios/cases/message_admission_contract.py) | B05.01, B05.02, B05.03, B05.04 | 六种不合法输入和合法 null、整数等对照；执行轨迹只含通过项。不外推其他 SDK 或任意 schema。 | matching_candidate_source:PASS×2 |
| [message_response_contract](../scenarios/cases/message_response_contract.py) | B06.01, B06.02, B06.03, B06.04 | 明确业务异常/未处理异常/非法结果/合法结果；既有副作用一次。不推导重启后的其他重试。 | matching_candidate_source:PASS×2 |
| [node_observer_parameters](../scenarios/cases/node_observer_parameters.py) | H14.01, H14.03 | Node snake_case 三筛选与错误 camelCase 对照。未独立验证全部窗口边界。 | matching_candidate_source:PASS×2 |
| [notify_telemetry_semantics](../scenarios/cases/notify_telemetry_semantics.py) | H13.01, H13.02, H13.03, H13.04 | 控制类型不泄漏、通知原始数据与审计、无订阅仍只视为受理。不证明端到端阅读或持久遥测。 | matching_candidate_source:PASS×2 |
| [object_python_lifecycle](../scenarios/cases/object_python_lifecycle.py) | G01.01, G01.02, G02.01 | Python 0、257B、8MiB 的摘要及 close 可见；257B 覆盖与一次删除。未测物理身份、重复删除、256MiB、Node/Rust。 | candidate_source_differs:FAIL×2, matching_candidate_source:PASS×2 |
| [object_python_reference_roundtrip](../scenarios/cases/object_python_reference_roundtrip.py) | G04.03, G08.01, G08.03 | 两个 Python 域同路径不同所有者，嵌套引用读回9.9 MB摘要。没有抓帧实测大小和其他 SDK。 | matching_candidate_source:PASS×2 |
| [objects](../scenarios/cases/objects.py) | G07.01 | Linux put 后强杀并重启内核，8MiB 文件摘要相同。没有单独域重启、无 TTL 与清历史。 | other_build:PASS×1 |
| [observer_instance_counter_deltas](../scenarios/cases/observer_instance_counter_deltas.py) | H12.01, H12.02, H12.04 | 同内核 sent/terminal 各增一，发出观察数不同，重启换实例。没制造观察丢弃。 | matching_candidate_source:PASS×2 |
| [observer_lifecycle_snapshots](../scenarios/cases/observer_lifecycle_snapshots.py) | H10.01, H10.02, H10.03, H10.04, H10.05 | 初始、失败候选及滚动转换，原真调用与镜像对照。未覆盖每类并发和观察饱和。 | matching_candidate_source:PASS×2 |
| [observer_queries_bounded](../scenarios/cases/observer_queries_bounded.py) | H09.01, H09.02, H09.03, H14.01, H14.02, H14.04 | 280 次 Python 调用，窗口过滤、100/1000 与无内容递归。未覆盖所有其他只读查询。 | candidate_source_differs:FAIL×1, matching_candidate_source:PASS×2 |
| [observer_restart_streams](../scenarios/cases/observer_restart_streams.py) | H10.02, H10.04, H11.03 | 域自动重启保持 stream，宿主重启换 stream 基线。不证明饱和恢复。 | candidate_source_differs:INFRA_ERROR×1, matching_candidate_source:PASS×2 |
| [outbox_write_failure](../scenarios/cases/outbox_write_failure.py) | D01.01, D01.02, D01.03 | 接收事务写 outbox 语句中止，独立执行、账本和恢复对照无伪受理。不覆盖其他接收事务和崩溃切点。 | other_build:PASS×1 |
| [owner_lock](../scenarios/cases/owner_lock.py) | A09.01, A09.02 | 同库竞争与维护争抢的明确拒绝、有效实例前后独立读回。未验证所有别名、退出后恢复。 | other_build:PASS×2 |
| [process_group_crash](../scenarios/cases/process_group_crash.py) | J12.01, J12.02 | Linux 原始进程组、故障退出与独立 PID/收敛取证。未证明守护初始化、Windows Job 或离组后代。 | candidate_source_differs:PASS×1, other_build:PASS×1 |
| [progress_state_isolation](../scenarios/cases/progress_state_isolation.py) | H06.01, H06.03, H06.04, H06.05, H06.06 | 两域同 key、终态去活动、退出仅清己方、不入普通历史。未测代际滚动竞争及全非法输入。 | matching_candidate_source:PASS×2 |
| [recovery_abort](../scenarios/cases/recovery_abort.py) | D09.01, D09.03 | 启动恢复事务模拟 SQL 中止；坏操作前后保持原状态且可重试。不是二次强杀或所有 CP08。 | candidate_source_differs:PASS×1, other_build:PASS×1 |
| [recovery_outbox_delete_abort](../scenarios/cases/recovery_outbox_delete_abort.py) | D09.01, D09.03 | 恢复删除 outbox 中止，两次失败快照一致、解除后可收敛。不是崩溃或介质故障。 | candidate_source_differs:PASS×1 |
| [registration_accept](../scenarios/cases/registration_accept.py) | B01.01, B01.02, B01.03, B01.04 | Python 多 handler/type/version 和示例可发现与真实调用。其余两 SDK 待测。 | candidate_source_differs:INFRA_ERROR×4, candidate_source_differs:PASS×2 |
| [registration_limits](../scenarios/cases/registration_limits.py) | B03.01, B03.02, B03.03 | Python 128/32/128UTF8/1MiB 维度三点及旧路由不变。不外推其他 SDK。 | candidate_source_differs:FAIL×1, candidate_source_differs:PASS×1, matching_candidate_source:PASS×2 |
| [registration_reject_atomic](../scenarios/cases/registration_reject_atomic.py) | B02.01, B02.02, B02.03 | 七种非法混批错误及原代际没有半注册。不外推语言和未明列组合。 | candidate_source_differs:PASS×7, matching_candidate_source:PASS×1 |
| [rolling_generation_contracts](../scenarios/cases/rolling_generation_contracts.py) | B08.02, B08.03, J03.01, J03.03, J03.04 | 候选未 ready 保持旧，已投旧调用用旧 schema、新调用用新 schema。注册注销竞争另验。 | matching_candidate_source:PASS×2 |
| [rolling](../scenarios/cases/rolling.py) | J03.03, J04.02, J04.03 | Linux 合法升级与失败候选，实际执行代际顺序。非所有失败切点或 Ready 延迟。 | other_build:PASS×1 |
| [schema_and_history_checks](../scenarios/cases/schema_and_history_checks.py) | A08.01, A08.02, A08.03, A08.04 | 核心漂移启动拒绝；域表加列和坏历史由 --check 捕获，常规启动不篡改。未穷举每项漂移。 | candidate_source_differs:PASS×1, matching_candidate_source:PASS×2 |
| [schema_registration_limits](../scenarios/cases/schema_registration_limits.py) | B04.01, B04.02, B04.03 | 三类阈值、合法本地引用与循环/动态/嵌套 id 对照。复杂 regex 和实际资源预算待证。 | matching_candidate_source:PASS×2 |
| [source_disconnect](../scenarios/cases/source_disconnect.py) | C09.01, C09.03, D02.02 | 已收后源断，目标仅一次，权威已提交结果用独立持久读回。未证明不可达回执不会推新代际的所有变体。 | candidate_source_differs:PASS×3 |
| [storage_concurrent_consistency](../scenarios/cases/storage_concurrent_consistency.py) | F03.01, F03.02, F03.03, F03.04 | 两域同 ID 隔离、并发 patch 与一致读回、独立 SQL。不声称大规模压力。 | matching_candidate_source:PASS×2 |
| [storage_corrupt_json_is_not_null](../scenarios/cases/storage_corrupt_json_is_not_null.py) | F11.01, F11.02, F11.03, F11.04 | 坏 params/data 与合法 null；patch 和离线维护拒绝，明确替换后成功。不是所有索引和损坏形态。 | candidate_source_differs:FAIL×2, matching_candidate_source:PASS×2 |
| [storage_field_registration_atomicity](../scenarios/cases/storage_field_registration_atomicity.py) | F06.01, F06.02, F06.04 | 新字段登记 SQL 失败，已写记录与字段同时回滚，恢复后可用。不是 COMMIT 或崩溃。 | matching_candidate_source:PASS×2 |
| [storage_filters](../scenarios/cases/storage_filters.py) | F04.01, F04.02, F04.03, F04.04 | 独立 map 判断精确类型、多键、data/params、limit。不是多种索引状态。 | other_build:PASS×1 |
| [storage_index_rebuild_consistency](../scenarios/cases/storage_index_rebuild_consistency.py) | F04.05, F05.01, F05.02 | 六阶段无索引、有索引、第二列、删除和重建，查询与元数据对照。未测试维护中止。 | matching_candidate_source:PASS×2 |
| [storage_ownership](../scenarios/cases/storage_ownership.py) | F02.01, F02.02, F02.03 | 跨域读、本域更新、跨域三写拒绝且独立物理行不变。未覆盖所有进程与字段形态。 | other_build:PASS×1 |
| [storage_page_byte_limit_boundaries](../scenarios/cases/storage_page_byte_limit_boundaries.py) | F08.02, F08.03, F08.04 | 2,096,431B 含游标、2+1、单条超限显式错。单条负对照而非所有边缘字节。 | matching_candidate_source:PASS×2 |
| [storage_page_interleaved_writes](../scenarios/cases/storage_page_interleaved_writes.py) | F10.01, F10.02, F10.04 | 七次页间写、limit 1/3，移动与重见按独立键集。未验证页内并发写。 | matching_candidate_source:PASS×2 |
| [storage_page_row_limit_boundaries](../scenarios/cases/storage_page_row_limit_boundaries.py) | F08.01, F08.03 | 0/1/2000/2001 条数，2001 小行都不漏。未触字节上限。 | matching_candidate_source:PASS×2 |
| [storage_pagination](../scenarios/cases/storage_pagination.py) | F07.01, F07.02, F07.03, F07.04, F09.01, F09.02, F09.03 | Linux data 整数和字符串双向并列排序，坏游标、换排序及同库重启。params/时间列、独立库及库副本待测。 | other_build:PASS×1 |
| [storage_pending_order_quota](../scenarios/cases/storage_pending_order_quota.py) | F12.01, F12.03 | 63/64/超额，溢出字段后来可查，离线提升释放名额。未证明提示或稀疏、深页性能。 | matching_candidate_source:PASS×2 |
| [storage](../scenarios/cases/storage.py) | F01.01 | 20 个已确认数据重启后由 SDK 与独立 SQL 读回。仅持久读回，不是完整 CRUD。 | other_build:PASS×1 |
| [subprocess_stdio_is_not_ipc](../scenarios/cases/subprocess_stdio_is_not_ipc.py) | A06.01, A06.02, A06.03 | 每端244行、120帧形状、无效UTF8替换，实际业务执行两次。未测 EOF 截断。 | matching_candidate_source:PASS×2 |
| [supervisor_public_lifecycle](../scenarios/cases/supervisor_public_lifecycle.py) | J01.01, J01.02, J01.03, J01.04 | 启动/停止/更新/重启/接入/卸载，控制无效目标与重复操作。不证明竞争。 | matching_candidate_source:PASS×2 |
| [supervisor_repeated_lifecycles](../scenarios/cases/supervisor_repeated_lifecycles.py) | J14.01, J14.02 | 8轮、4类失败候选，拆卸后无路由或PID。非1000轮，无泄漏趋势。 | matching_candidate_source:PASS×2 |
| [supervisor_restart_limits](../scenarios/cases/supervisor_restart_limits.py) | J10.01, J10.02 | auto_restart 开关、最大次数和700ms延迟。不验证显式 stop 与排队重启竞态。 | matching_candidate_source:PASS×2 |
| [system_stream_subscription_lifecycle](../scenarios/cases/system_stream_subscription_lifecycle.py) | H07.01, H07.02, H07.03, H07.04 | 四系统流、控制启停、同名业务四阶段与独立审计。不补未执行的回调顺序变体。 | matching_candidate_source:PASS×2 |
| [target_exit](../scenarios/cases/target_exit.py) | D05.02, E05.03 | 旧目标退出后失败、同名新代际仅执行新请求，物理账本空。不是慢/停读、临时回收或所有故障切点。 | other_build:PASS×1 |
| [target_lifecycle_admission](../scenarios/cases/target_lifecycle_admission.py) | C08.01, C08.02 | 不存在、未就绪、已卸载拒绝且不留投递；重挂后新请求通过。注册注销高并发待验。 | candidate_source_differs:FAIL×1, matching_candidate_source:PASS×2 |
| [terminal_deferred_commit_failure](../scenarios/cases/terminal_deferred_commit_failure.py) | D06.01, D06.02 | 延迟外键导致真实 COMMIT 失败；账本回滚，无伪成功，同实例续跑。没测崩溃或已成功提交后丢回执。 | matching_candidate_source:PASS×4 |
| [terminal_messages_delete_abort](../scenarios/cases/terminal_messages_delete_abort.py) | D06.01, D06.02 | 故障在 DELETE live，语句回滚且不发成功。不是 Windows 或 COMMIT/崩溃样本。 | candidate_source_differs:INFRA_ERROR×1, candidate_source_differs:PASS×1 |
| [terminal_outbox_delete_abort](../scenarios/cases/terminal_outbox_delete_abort.py) | D06.01, D06.02 | 故障在 DELETE outbox，语句回滚且不发成功。不是 Windows 或 COMMIT/崩溃样本。 | candidate_source_differs:INFRA_ERROR×1, candidate_source_differs:PASS×1 |
| [terminal_write_failure](../scenarios/cases/terminal_write_failure.py) | D06.01, D06.02 | 故障在 INSERT audit，语句回滚，旧任务不重做。不是 COMMIT、掉电或 Windows 样本。 | candidate_source_differs:PASS×3, other_build:PASS×1 |
| [wire_identity](../scenarios/cases/wire_identity.py) | B07.02, B07.03, C02.01, C02.02, C02.03, C03.01, C03.02, C05.01, C12.01 | Linux 同源合成提交、混合扇出、身份及独立执行记录。不覆盖所有窗口/策略组合或资源回收。 | other_build:PASS×1 |

## B、C、D、F、G 组显式变体和判据

每个字段的值是显式参数。多个字段需按契约配对；不适用的组合逐项说明，不能静默跳过。收到旧结果不等于命中任何一个切点。
A/E/H/J/K/L/M 的详细变体表仍待逐项复核。

| 原子项 | 参数 | 通过判据 |
|---|---|---|
| D01.01 | point=begin / before_live_insert / after_live_insert / before_outbox_insert / after_outbox_insert / before_submission_index_insert / after_submission_index_insert / before_commit / after_commit_before_dispatch；fault=statement_abort / process_exit (only where physically applicable) | 切点日志或独立探针须证明故障落在声明的前/后；未校准的中断不得计入该变体。 |
| D01.02 | commit=not_reached / failed / completed_control | 以同一 logical_id 读 live/outbox/submission 三项，未提交为 0/0/0，提交对照全部存在；检查期间不发送业务。 |
| D01.03 | commit=pending / aborted / success_control | 未提交前，无 Sent 成功回执且目标 side-effect count=0；提交对照先见三项再见 Sent/目标接收。 |
| D02.01 | source_delivery=terminal_not_reachable；point=commit_done_before_sent_delivery；exit=kernel | 故障前接收三项已提交且发端 Sent 未收到；重启后只一条审计失败/未知、无旧投递、新代无旧业务。 |
| D02.02 | source_only=disconnect；target=received_and_gated | 先独立观察已交付，再断源提升目标门控；目标只执行一次且成功结果保留，不要求断源者收到回执。 |
| D03.01 | point=before_enqueue / before_first_byte / after_partial_write / after_final_byte_before_flush / after_flush_before_received；exit=kernel | 记录实际写入字节数及目标没有 Received 的证据；用户态排队不等于真实物理写入。 |
| D03.02 | point=each_cp03_without_received | 对同一 ID，目标独立未确认执行，结果不得为业务成功；允许恢复后明确 execution_failed/unknown。 |
| D03.03 | restart=once / twice；point=each_cp03_without_received | 重启后旧 delivery ID 在 outbox 为 0，新目标执行记录中旧 ID 为 0，正对照的新 ID 可完成。 |
| D04.01 | phase=received / started；point=before_update / after_update_before_commit / after_commit_before_publish / after_publish；fault=statement_abort / process_exit (only where physically applicable) | 每次据独立账本和观测事件校准相对顺序；单纯 UPDATE 中止不得升级成 COMMIT 后发布切点。 |
| D04.02 | phase=received / started；persisted=no / yes | 给定阶段回执仅在同阶段持久事实之后可见；失败前置时该阶段回执不得出现；不得影响前序合法阶段。 |
| D04.03 | phase=received / started；outcome=known_not_executed / unknown | 恢复终态唯一；独立执行账本决定可证事实，不能把运行未知改报未执行或成功。 |
| D05.01 | point=before_effect / during_effect / after_effect_before_reply；victim=target / kernel | 独立可刷盘标记确认切点，目标与内核的退出分别取证；未校准实际时刻归 INFRA。 |
| D05.02 | victim=target / kernel；effect=absent / partial / committed；delivery=bound_generation | 审计状态、原因与观察顺序能解释故障；从证据推不出执行结果时必须保留 unknown。 |
| D05.03 | after=target_replacement / kernel_restart | 一次试验前后独立副作用条目不因恢复新增；新独立请求正对照可推进。 |
| D06.01 | point=terminal_validation / delete_live / delete_outbox / insert_audit / before_commit / commit_failure / after_commit；fault=statement_abort / deferred_constraint / process_exit (by applicable point) | 实际故障点由拒绝类型/触发点及前后快照证明；延迟外键 COMMIT 失败不计崩溃窗口，反之亦然。 |
| D06.02 | fault=delete_live_abort / delete_outbox_abort / insert_audit_abort / deferred_fk_commit / precommit_exit | 未提交时 Started 和关联 outbox 不被部分删除，audit 不得留 Completed，源不得收到成功；与基线成功对照。 |
| D06.03 | after=commit_before_send / commit_after_send / after_restart | 同 ID 仅一条完整终态，按现有账本接口读回原始结果与身份；重启后与故障前比对不变。 |
| D07.01 | point=before_receipt_enqueue / after_enqueue_before_write / partial_write / after_full_write / before_pending_cleanup / after_pending_cleanup | 终态事务先验确已提交；连接/传输观测要区分积压、部分帧和完整帧。 |
| D07.02 | delivery=source_disconnected / partial_receipt / full_receipt | 按 ID 读取权威结果及载荷摘要等于提交前独立记录，回执丢失不反删终态。 |
| D07.03 | consumer=old_source / new_generation；recovery=restart / reattach | 旧待写最终为零，新代际捕获旧终态帧数为零；其合法新请求可查。 |
| D08.01 | setup=started_and_real_outbox；exit=forced_kernel_only | 杀前独立 SQL 必须看到目标 ID 的 Started 和至少一条实际 deliver；缺其中一项不得当重现。 |
| D08.02 | restart=first / second；old_delivery=known_id | 每轮旧行都已清理且独立执行次数不再增；恢复不可把第二次零重放推断为第一次成功。 |
| D08.03 | fixture=audit_terminal_without_live_with_outbox | 起点三者分别有/无/有；启动后 audit 内容相同，孤立 outbox 无，旧调用不执行。 |
| D08.04 | baseline=previously_completed / failed_in_recovery | 正对照终态内容不变，原旧在途明确审计；记录不能因删除 outbox 被清空。 |
| D09.01 | point=bad_row_validation / resolve_live / clean_outbox / before_commit / after_commit；fault=statement_abort / process_exit (by applicable point) | 校准切点并在再次启动前读取库；不能凭最后一次成功倒推出中断位置。 |
| D09.02 | fault=second_forced_exit / synthetic_write_failure | 每种失败独立收集 OS 退出或 SQLite 错误，保留前后快照，二者不能互相算覆盖。 |
| D09.03 | dependency=restored；restart=first / second | 失败时无半提交，依赖恢复后连续两次得到相同规范化状态：无旧 live、无旧 outbox、审计仅一份。 |
| D10.01 | phase=admission / progress / terminal；error=full / busy / locked / ioerr / readonly | 记录真实 SQLite 错误代码与精确阶段；SQL 触发器不能替代真实 FULL/IOERR 等介质结果。 |
| D10.02 | phase=admission / progress / terminal；commit=no | 同一 ID 在输出回执与观察流皆无未持久成功；SQL 终态也相符。 |
| D10.03 | db=still_failed；client=reachable / unreachable | 可达时明确反馈失败并带诊断，不假称落盘；不可达时没有把本地反馈当跨重启审计。 |
| D10.04 | phase=before_failure / after_media_restored | 既有历史的 ID/状态/载荷不变；解除介质故障后新调用完成且无旧队列重放。 |
| D11.01 | field=live_status / live_json / outbox_frame / outbox_priority / outbox_delivery_id / index | 独立读回验证损坏类型，正常同形对照通过；不能将坏 JSON 一次错误算作其他字段。 |
| D11.02 | input=bad_live / bad_outbox；entry=boot | 启动拒绝且不分配业务路由；独立校验未清空坏行；观察不到真实入口必须标未验。 |
| D11.03 | input=bad_history；entry=check / on_demand_query / normal_boot_control | --check 或按需读取按范围报告错误；普通启动不得被认定全扫；分入口留证。 |
| D11.04 | fixture=healthy_history / bad_row | 失败前后正常历史与坏行原始值相同，无静默删行或修表；正常副本仍可读取。 |
| D12.01 | rows=100000 / 1000000；lookup=message_id / logical_id | 在每档和每入口核对精确 ID/状态与原载荷摘要，不以行数为成功。 |
| D12.02 | rows=100000 / 1000000；restart=before / after | 同一组样本 ID 对照重启前后的身份、终态和载荷；不得用另库等量数据替代。 |
| D12.03 | rows=100000 / 1000000；payload=baseline / larger_fixed；phase=boot_idle | 固定宿主、采样窗口、初始 RSS 和阈值后比较内存趋势；未定义阈值或采样不可判 PASS。 |
| D13.01 | fault=persistence_failed；source=receipt_unreachable | 同时保留故障装置命中、源连通状态与数据库快照，排除只是接收者超时。 |
| D13.02 | retry=same_session_same_seq；db=failed / restored | 没有 durable 成功假象或未知请求自动变成新执行；按公开重提/去重契约对照。 |
| D13.03 | visibility=local_feedback / restart_audit | 分别记录本地失败与重启后审计实际存在性；未持久结果不冒称重启仍可查。 |
| D14.01 | contender=same_path / canonical_alias；phase=first_owner_active | 真实进程/DB 只出现一名写所有者，失败者不进入恢复写。 |
| D14.02 | phase=first_owner_forced_exit；contenders=two_or_more；start=overlapped | 证明首实例已退出、新进程争用重叠，只有胜者能运行恢复、新业务可用。 |
| D14.03 | observer=original_audit / recovery_trace / os_owner | 同一数据库身份的三份独立证据合成，无并行修库、无重复终态，旧历史不被改写。 |
| F01.01 | op=insert_then_query_existing / query_missing | compare exact IDs and data to independent map; missing query has zero items. |
| F01.02 | op=duplicate_insert / upsert_same_id | duplicate fails without modifying data or timestamps; upsert changes only the target record under documented identity rules. |
| F01.03 | op=patch / replace；payload=nonoverlap / existing_key | patch preserves unrelated keys; replace drops unprovided keys; independent data equals intended result. |
| F01.04 | existing=yes / no | delete existing removes one target; absent deletion leaves count and all records unchanged under contract. |
| F01.05 | payload=explicit_json_null / missing / object_control | decode valid null as null, not missing or corrupt; compare public reply and stored JSON. |
| F01.06 | stage=after_each_op | compare operation return, IDs, count and values to independent map before taking next mutation. |
| F02.01 | actor=other_owner；op=query | authorized read returns target's records only with exact data and identity. |
| F02.02 | actor=other_owner；op=insert / update / delete | each mutating request is denied; target table, timestamps and owner result unchanged. |
| F02.03 | actor=owner；op=insert / update / delete | matching owner operation performs expected change; another table remains unchanged. |
| F03.01 | id=same；write=disjoint_patch / competing_replace | all nonoverlapping patch fields survive; replacement returns an entire valid generation, not a partial mix. |
| F03.02 | id=different_within_domain / same_across_domains | physical key contributes only to selected namespace and no unrelated row changes. |
| F03.03 | read=before_overlap / during_overlap / after_overlap | every observed record equals a complete committed state; invalid/partial JSON forbidden. |
| F03.04 | scope=one_operation；group=uncoordinated_batch_control | do not require work across separate calls to be transactional; preserve only guarantees of individual operations. |
| F04.01 | json_type=missing / null / bool / int / float / object / array；equality=exact / different | IDs match independent JSON-aware comparator; missing is not null and true is not 1. |
| F04.02 | key=unicode / dot / bracket；value=unicode / ascii_control | literal keys compare as atomic names; no accidental nested selector. |
| F04.03 | match_origin=data / params / both / neither | one matching column suffices per key; neither does not pass. |
| F04.04 | clauses=1 / 2_or_more；limit=1 / all | all requested keys must match before count/limit is applied; ordering as documented. |
| F04.05 | index=absent / built / removed / known_one_column_only | fixture and oracle unchanged; compare result IDs/count across all phases. |
| F05.01 | state=absent / built / removed / new_column_without_index / both_built | query results equal the same live fixture expectation, including newly discoverable column. |
| F05.02 | observation=registry / physical_index / public_query | registry keys/columns and index rows correspond without asserting a planner implementation. |
| F05.03 | maintenance=interrupted / retry / control | marked interrupted at known step, no data/field loss, second execution reaches same usable result as clean control. |
| F06.01 | point=record_insert / record_update / record_delete / field_registration / before_commit / commit_failure / after_commit；fault=statement_abort / process_exit_by_applicable_cutpoint | fault marker establishes actual step; don't equate statement failure and crash. |
| F06.02 | commit=failed / confirmed | failed leaves pre-state records and registry intact; confirmed leaves new record and field facts consistent, with no false success. |
| F06.03 | maintenance=index_build_failure / post_restore_retry | failed maintenance preserves original records; retry makes index usable without data rewrite. |
| F06.04 | phase=after_dependency_restored | read with public API plus SQL oracle, new permitted write can commit. |
| F07.01 | sort=created_at / updated_at / data_integer / params_integer / data_string / params_string；direction=asc / desc | expected keys independently sorted by documented data type/direction, excluding untyped/missing/null keys where required. |
| F07.02 | tied_key=two_or_more_distinct_record_ids；direction=asc / desc | exact record ID ordering resolves equal keys in both directions. |
| F07.03 | page_size=1 / 2 / multiple_pages | traverse frozen dataset; concatenated IDs equal full independently sorted list without repetition. |
| F07.04 | position=first / middle / last / empty | count equals items length; has_more matches remaining records; cursor exists only when more. |
| F08.01 | limit=0 / 1 / 2000 / 2001；fixture=2001_small_rows | valid limits exact, invalid explicit contract rejection; bytes comfortably under 2MiB. |
| F08.02 | serialized_bytes=below_cap_including_cursor / above_cap；cap=2097152 | complete serialized page and cursor fit; if crossing cap would truncate a row, paginate instead. |
| F08.03 | stop_reason=row_budget / byte_budget；position=lookahead_record | use exact returned cursor; every excluded complete record is reachable next, no duplicate or omission. |
| F08.04 | row=one_oversize_item / normal_control | oversize single returns resource_exhausted, not empty terminal page; unrelated query remains usable. |
| F09.01 | cursor=malformed / altered_signature / valid_control | invalid token rejected explicitly; control resumes from correct boundary with exact contents. |
| F09.02 | change=domain / filter / sort / independent_db | valid original cursor is refused at each mismatched scope, no partial rows emitted. |
| F09.03 | same_db=restart | same signed cursor resumes with documented snapshot semantics after process replacement. |
| F09.04 | copy=complete_db_with_identity / independent_id_control | identity-preserving copy accepts original cursor, independent fixture rejects. |
| F10.01 | mutation=insert_before / insert_after / delete / move_key / change_filter_membership | between pages compute expected live keys strictly after cursor; append results are not treated as a frozen snapshot. |
| F10.02 | limit_change=1_to_3 / 3_to_1 | same cursor with new valid limit returns exactly the corresponding keyset prefix. |
| F10.03 | writer=overlap_single_query | use gated writer and independent old/new snapshots; a complete page matches one permitted view, not a mix. |
| F10.04 | movement=already_read_record_moves_forward / unseen_record_moves_behind | reappearance or absence allowed only when consistent with key movement; refresh reveals current full dataset. |
| F11.01 | corrupt_column=params / data；entry=query / offline_maintenance | isolated malformed JSON yields explicit error identifying affected row/column; failed maintenance leaves records untouched. |
| F11.02 | corrupt_column=data；op=patch | explicit storage failure and independent encoded row unchanged, not converted to null. |
| F11.03 | fixture=valid_null / malformed_control | valid null returns normal data and honors supported semantics, corrupt control stays rejected. |
| F11.04 | op=explicit_data_replace / explicit_upsert | authorized replacement produces exact intended row and offline maintenance succeeds afterwards. |
| F12.01 | pending=63 / 64 / 65th_request / after_promotion_reuse | physical registry count does not exceed 64; promoted request leaves queue and new item can use freed slot. |
| F12.02 | pending=below_cap / at_cap / repeat_above_cap；observer=structured_diagnostics | diagnostics within documented bound, repeated same request doesn't yield unbounded state or warnings. |
| F12.03 | match_density=sparse / control_dense；index=absent / present | ordered matches equal independent scan independent of index; no performance claim without predeclared workload. |
| F12.04 | page_depth=initial / deep；layout=sparse / dense | declare dataset size, latency metric and envelope before run; compare all results and use controlled workload, not ad hoc extrapolation. |
| G01.01 | sdk=python / node / rust；size_bytes=0 / small / 8388608 / 268435456 | each supported installed SDK creates and reads exact independently hashed bytes; preserve binary/wheel digest and disclosure of fixture bounds. |
| G01.02 | op=get / list；fact=size / type / virtual_path / owner | metadata exactly matches fixture and namespace, list exposes one authoritative entry. |
| G01.03 | write=initial / overwrite_same_virtual_path；content=distinct | after confirmed overwrite content hash reflects new bytes, physical identity remains stable according to C4 contract. |
| G01.04 | delete=present / repeat_absent | both authorized deletes obey documented return semantics, and object remains unavailable without side effects to others. |
| G02.01 | sdk=python / node；phase=open_written_flushed / close_confirmed | not committed before close; close on SDK success makes index and bytes available. |
| G02.02 | sdk=rust；phase=before_put / after_put | staging alone not visible; only successful explicit put yields authoritative file entry. |
| G02.03 | sdk=rust；exit=drop_without_put | no new public object or modification to prior object, leftover staging tracked separately. |
| G02.04 | entry=python_close / node_close / rust_explicit_put | report each SDK's own receipt mechanism and lifecycle, not a common made-up operation. |
| G03.01 | actor=second_domain；op=get / list / delete | authorized cross-domain operation returns correct owner fact and documented delete effect. |
| G03.02 | actor=nonowner；class=negative_owner_admission | defensive boundary check only: nonowner write rejection preserves authoritative target metadata and hash; do not construct imitation or bypass recipes. |
| G03.03 | actor=owner；class=valid_owner_admission | same fixture owner's permitted write succeeds and updates only its own file. |
| G04.01 | path=plain / nested / normalizable / unicode_or_allowed_punctuation | expected canonical name from signed contract; get/list/physical identity agree for each allowed input. |
| G04.02 | path_class=contract_invalid；control=ordinary_allowed_path | validate documented invalid classes defensively with synthetic inputs only; report rejection and absence of object side effects. |
| G04.03 | name=same；owners=two_distinct | two separately hashed files at same virtual path resolve to respective owners and do not affect each other. |
| G04.04 | overwrite_count=two_or_more；version=different_contents | same namespace path gives one public entry and expected latest bytes after each success. |
| G05.01 | point=staging_write / midwrite；sim=local_fixture_failure | confirm actual staging writes failed or truncated, then no public success or unintended file adoption. |
| G05.02 | point=flushed_before_close；exit=isolated_domain_termination | confirm gate before close and true exit; another authorized domain sees no newly published result. |
| G05.03 | point=before_index_commit / after_index_commit；exit=isolated_host_termination | compare index and bytes after restart to actual commit side; committed and uncommitted outcomes distinguished. |
| G05.04 | location=staging / domain_root / index | reconcile file/registry state: no unindexed domain-root artifact, staging remainder explicitly separate. |
| G06.01 | operation=rename / stat / unlink；fault=isolated_fs_failure | named actual FS failure produces contract outcome, not a synthetic application error. |
| G06.02 | fault=missing_file / full_volume / permission_denied；phase=failed / recovered | exact error surface and restored positive control. No failure injection on live machine volumes. |
| G06.03 | state=index_entry_present_file_missing | report documented status and leave other entries intact; don't claim missing means silently deleted. |
| G06.04 | phase=after_failure / after_recovery | reconcile index to data and receipts, no new unindexed root object or false success. |
| G07.01 | restart=domain_only / kernel；op=get / list | same bytes, owner/path and file presence after each independently witnessed restart on same volume. |
| G07.02 | event=detach / history_cleanup | positive file controls survive while domain removed/history actually changed. |
| G07.03 | elapsed=long_or_controlled_supported_clock | verify no policy-driven expiry in declared interval, don't treat short polling as absence of TTL in all environments. |
| G08.01 | source_sdk=python / node / rust；target_sdk=python / node / rust | each supported pair passes owner+path and recipient digest matches bytes without substituting inline data. |
| G08.02 | payload=small / large；observation=wire_metadata / receiver_digest | retained transport measurement must bound metadata and show no inline large payload; digest alone does not prove IPC size. |
| G08.03 | virtual_path=same；owner=source / receiver / independent_owner_if_applicable | normal refs select annotated owner bytes; receiver's own object remains distinct. |
| G08.04 | resolution=rust_explicit / python_auto / node_auto | positive test invokes documented language path and marks unsupported conversion rather than treating it as regression. |
| G09.01 | outcome=unknown；prior=write_attempt_once | no automatic repeat; authoritative query resolves only information actually present in contract. |
| G09.02 | caller_staging=retained；readback=after_reconnect | caller staging and committed facts distinguished until official state known. |
| G09.03 | operations=put_get / put_delete / get_delete / put_get_delete | record ordering and admissible results for concurrent operations; if no signed semantics mark SPEC_GAP. |
| G09.04 | phase=after_ambiguity / after_race | index and root reconcile with no unindexed object; staging separately listed. |
| B01.01 | sdk=python / node / rust；handler_count=one / multiple | successful registration routes have exactly declared names and each callable receives matching contract. |
| B01.02 | message_types=one / multiple；handler=shared / separate | each type routes once to declared handler; a different type doesn't borrow rules. |
| B01.03 | contract_version=two_declared_versions；view=full | discoverable purpose, version, schema and example match accepted declarations and current generation. |
| B01.04 | sdk=python / node / rust；call=legal_for_each_type | actual execution and response validate against target used for that type. |
| B02.01 | invalid=duplicate_handler / duplicate_type / purpose_empty / version_wrong / schema_absent / example_absent / example_invalid；mix=one_invalid_plus_valid | each invalid batch yields explicit diagnostic and positive-only control succeeds. |
| B02.02 | invalid_position=first / middle / last；view=before / after | valid item from rejected batch never becomes discoverable or callable. |
| B02.03 | active_old=yes / no；attempted_override=yes | pre-existing route and schema still correspond to original instance; rejected registration creates no typed alias. |
| B03.01 | dimension=128_handlers / 32_types / 128_utf8_bytes / 1048576_declared_bytes；input=below / at / above | accepted below or at each ceiling, explicit refusal above; measure per contract unit. |
| B03.02 | input=above；active_old=yes / no | no handler from rejected batch appears, old routing untouched. |
| B03.03 | payload=ascii / multibyte；normalization=kernel_expected_serialization | manifest records byte count at authoritative encoding; character count never substituted. |
| B04.01 | dimension=16384_bytes / 32_levels / 512_expanded_nodes；input=below / at / above | measure actual serialized/depth/expanded count; positive and below/above on one axis at a time. |
| B04.02 | ref=local_literal / local_dag；baseline=no_ref | registered contract and legal example accepted, actual valid input handled. |
| B04.03 | ref=cyclic / dynamic / nested_id / external | reject independently under public schema subset; no external lookup inferred from rejection alone. |
| B04.04 | regex=ordinary / complexity_limit；bound=version_documented | verify allowed control and documented rejection; undefined limit separately blocked, no invented milliseconds. |
| B04.05 | metric=network_attempts / cpu_or_wall_time / peak_memory；scale=moderate / admitted_limit | isolated evidence shows no network resolution and bounded verification against predeclared resource envelope. |
| B05.01 | input=params_not_object / data_illegal / type_unknown / extra_field / missing_required | each invalid variant explicitly rejected for the bound target. |
| B05.02 | input=explicit_null / absent / allowed_nonnull | compare to selected schema; null never recoded as absence. |
| B05.03 | input=legal_object / legal_integer / legal_null / other_declared_primitive | captured handler entry equals wire data for schemas admitting values. |
| B05.04 | input=each_rejected / valid_control | independent execution log has zero entries per rejected logical request and one for control. |
| B06.01 | result=explicit_business_failure | authoritative receipt preserves documented business status and payload. |
| B06.02 | result=unhandled_exception | reports execution failure without made-up successful payload, original effect distinguished. |
| B06.03 | result=invalid_success_structure；control=valid | failure names bound response contract and field, no genuine Completed success. |
| B06.04 | effect=already_committed；result=invalid_success | effect count exactly one, no automatic resend, rejection kept separate from effect. |
| B07.01 | target=accepting / rejecting / different_contract；dispatch=one_fanout | each result evidence matches its own target's bound contract. |
| B07.02 | target=bad_target / contract_invalid；mix=positive_sibling | each refused child has independent correct outcome and is never executed. |
| B07.03 | target=good_sibling；bad_sibling=before / after | execution count and result of good sibling remain as allowed regardless of bad sibling order. |
| B08.01 | operation=register / unregister；race=call_before / call_during / call_after | correlate actual target generation and its contract to all accepted calls; rejection must not land on a different target. |
| B08.02 | candidate=registered_not_ready / ready_control | active directory hides candidate before readiness and exposes expected active version after cutover. |
| B08.03 | old_request=started_before_cutover_finishes_after；schemas=incompatible | old receipt passes only old schema, new calls use new schema; no replay or premature response. |
| B09.01 | entry=python_sdk / protocol / control_pipe / cli_offline | each permitted entry shows its documented projection and only supported fields. |
| B09.02 | view=directory / full；filters=scope / exact_and / inactive / message_type | match exact known target set, ordering/contract inclusion per interface. |
| B09.03 | entry=cli / non_cli；type_filter=matches_one_of_many | CLI only strips nonmatching type details; complete non-CLI projection preserved where promised. |
| B09.04 | operation=discovery / help；example=would_change_fixture_if_called | execution side log stays empty until separately running example. |
| B10.01 | match=none；filter=valid | valid empty result with count zero; not an error or substituted default. |
| B10.02 | filter=bad_type / unsupported_value / invalid_combination | explicit diagnostic and no blended partial success. |
| B10.03 | response_bytes=below_3MiB / near_3MiB / above_3MiB；followup=narrow_filter | under budget complete; exceeds budget explicit error; narrowed request remains valid. |
| B10.04 | generation=candidate / draining / active | never publish inactive implementation contract beyond exposed status allowed; active contract correct. |
| B11.01 | shell=POSIX / PowerShell_7_3_plus；payload=single_quote / double_quote / backslash / unicode / nested_json | copy generated line unchanged; shell exit and actual handler data match expectation. |
| B11.02 | field=params / data / message_type | exactly preserve expected values and type casing at true target. |
| B11.03 | selector=db / config；instances=two | each invocation reaches intended isolated instance, independent per-instance proof. |
| B11.04 | operation=help / explicit_copy | help has no execution entry; running the invocation adds exactly one. |
| C01.01 | policy=durable / volatile / ephemeral；entry=request / send_wait | verify same bound ID and intended target, separately record each policy and API outcome. |
| C01.02 | outcome=success / business_failure / invalid_target_control；phase=sent / received / started / terminal_as_applicable | legal order by authoritative recorder; no repeated handler and completed payload exact. |
| C01.03 | policy=durable / volatile / ephemeral；read=while_inflight / after_terminal | only intended durable live/outbox/audit facts persist; temporary policy status not computed from durable history. |
| C02.01 | targets=unique / duplicate_adjacent / duplicate_separated；order=mixed | unique surviving children maintain contract order and duplicate target executes at most once. |
| C02.02 | targets=two_or_more；logical_submission=one | child IDs all distinct and all relate to same logical identity. |
| C02.03 | target=valid / invalid / incompatible_contract；order=varied | per-child receipt and independent executions match each target, good siblings unaffected. |
| C02.04 | policy=durable / volatile / ephemeral / mixed_if_supported | applicable fanout shape proves each policy's identity and persistence semantics without homogenizing them. |
| C03.01 | phase=inflight；repeats=two_concurrent / more_than_two；seq=same_positive | duplicate repeats return original identity and independent business execution count stays one. |
| C03.02 | phase=completed_within_window；seq=same_positive | replayed authority matches original terminal including data, no new ID or effect. |
| C03.03 | mutation=target / message_type / payload；seq=same_positive | per documented duplicate/conflict outcome, no new business request asserted accepted. |
| C03.04 | policy=durable / volatile；window=resident | returned identity and terminal correlate exactly to initial entry; do not add new execution. |
| C03.05 | point=before_complete_ingress / after_complete_ingress / before_identity_assignment / after_identity_assignment | no acceptance without defined complete submission; allocated identity is not duplicated or leaked across retries. |
| C04.01 | window_count=2047 / 2048 / 2049；target_seq=resident / evicted | verify actual retention boundary and old seq behavior on each side. |
| C04.02 | seq=gap / reordered / highwatermark / below_highwatermark | separate outcomes; no new business execution for stale request. |
| C04.03 | policy=durable / volatile / mixed；seq=evicted | explicit stale_submission for applicable retained policies, no regenerated logical ID. |
| C05.01 | phase=ephemeral_inflight；seq=same | specified reuse identity while pending, one effect. |
| C05.02 | phase=after_terminal_resource_release；seq=same | verify documented ephemeral behavior independently of durable stale semantics. |
| C05.03 | seq=0 / positive_control | compare assignment and authoritative return without assuming zero in dedup window. |
| C05.04 | fanout_policy=ephemeral_plus_retained；child=finished_ephemeral / retained_other | reclaim ephemeral without mutating result or identity obligations of retained siblings. |
| C06.01 | source=two_domains；seq=same | identities and business executions independent. |
| C06.02 | source=same_name；generation=old / new；seq=same | new session doesn't inherit old dedup; independently accepted IDs distinct. |
| C06.03 | kernel_instance=original / restarted / parallel_if_applicable；seq=same | ID and logical ID histories do not collide across instance boundaries. |
| C07.01 | repetition=received / started / completed | duplicate acknowledgements never replay the handler or alter accepted progression. |
| C07.02 | status=reversal / early / invalid_enum；control=legal_sequence | defensively log invalid state rejection, verify real ledger unchanged; only legal sequence advances. |
| C07.03 | stage=after_committed_terminal；later_transition=ignored_or_rejected | unique terminal payload remains byte-equivalent; no overwrite. |
| C08.01 | target=nonexistent / not_active / just_stopped；control=ready | invalid target not delivered; rejected outcome explicit with no handler entry. |
| C08.02 | target=reappears_with_same_name；prior=invalid | new generation has no deferred old deliveries; new valid submission works. |
| C08.03 | operation=register / unregister；relative_call=before / during / after | a legitimate admitted request arrives only at its bound generation, decision and dispatch traced together. |
| C09.01 | source=disconnect_after_target_received；target=gated | confirmed receiving followed by source disconnect doesn't cancel real target side effect, one execution. |
| C09.02 | source=reconnect_as_new_generation；old_terminal=completed_after_disconnect | new connection receives no unsolicited old result; fresh positive control returns. |
| C09.03 | outcome=committed_success / committed_error | existing ledger API returns exact authoritative terminal result and IDs; no inference from disconnected source. |
| C10.01 | exit=natural_fault；frame=complete_not_yet_consumed | independent trace and ledger prove sent complete terminal is preserved, not converted to unknown. |
| C10.02 | exit=natural_fault；frame=partial | incomplete record cannot cause successful terminal; separate from complete control. |
| C10.03 | exit=stop / restart；contrasted=natural_fault | terminal/cancellation outcome matches explicit supervisor operation and binding rules. |
| C10.04 | exit=each_tested_exit；count=by_message_id | audit contains at most one terminal outcome and coherent side-effect count under documented semantics. |
| C11.01 | disconnect=source_and_target_overlapping | both disappear, old obligations converge to correct state and unrelated probe still completes. |
| C11.02 | issuer=self_domain；action=stop / restart / detach_if_supported | per-action result and OS state converge within documented bound; no self-lock indefinite wait. |
| C11.03 | issuer=one_domain_controls_other；reciprocal=on / off | independent control records both outcomes; compatible operations complete without lock cycle. |
| C12.01 | policy=volatile / ephemeral；phase=inflight / after_terminal | no durable business audit or delivery rows; explicitly separate temporary transport storage. |
| C12.02 | boundary=target_replacement / kernel_restart | old work is not delivered to new generation even if IDs/seq reused. |
| C12.03 | policy=ephemeral；load=predeclared_rounds；phase=post_drain | identity memory or count post drain does not trend with total completion count. |
| C13.01 | framing=split / coalesced / CRLF / valid_unicode | defensive protocol conformance: exactly expected legitimate frames decoded and correlated. |
| C13.02 | framing_class=invalid_utf8 / invalid_json / over_limit_no_newline / valid_boundary | defensive boundary acceptance/rejection and explicit diagnostic per documented protocol; no exploit payload production. |
| C13.03 | observer=next_valid_frame / unrelated_endpoint / resource_budget | subsequent valid activity is either supported on stream or clean reconnect according to framing contract, unrelated domain unchanged and no resource growth. |
