# Qualification implementation backlog — PR #1 baseline

Baseline: `906bc00c21f22c9d4f15743865078b0b336e0dc6`. Authoritative requirements: [Qualification V1](QUALIFICATION-v1.md) and [catalog](../scenarios/catalog.json).

136 required families; 12 have partial executable samples; 124 have no executable sample; 0 fully qualified. All 136 remain open for complete coverage. These are implementation states, not kernel verdicts.

## Execution policy

- The deliverable is the test itself, not a green Kernel score. Never change Kernel/SDK production code, loosen assertions or suppress failures to make the target pass.
- Each case must have a proven precondition/cutpoint, independently derived expected result, observable evidence, bounded deadlines and isolated cleanup. A genuine contract violation is FAIL; an invalid fixture, unavailable capability or unverified fault is INFRA_ERROR/NOT_RUN, never PASS.
- Verify the oracle with known-good evidence and deliberate negative controls; retain failing kernel results and exact build/source hashes. No sample automatically qualifies a family.
- Add tests incrementally and commit each verified batch. Keep the registry and evidence website automatic. Do not add new scenarios by editing the dashboard.
- Prioritize durable transaction boundaries, identity, generation isolation, backpressure and resource ownership, then other facilities, SDK/platform matrix, property/fuzz/mutation/combination tests and long-duration gates.

## Inventory

| ID | Implementation state | Existing executable sample(s) | Required scenario |
|---|---|---|---|
| A01 | UNIMPLEMENTED | — | 正常启动、空域启动、启动文件装配、控制面动态接入；使用真实发布包 |
| A02 | UNIMPLEMENTED | — | 缺少入口、错误工作目录、未知字段、错误类型、重复域 ID、非法域/handler 名 |
| A03 | UNIMPLEMENTED | — | 保留环境变量伪造、大小写别名冲突、非法 env 键值、子域 env 覆盖 |
| A04 | UNIMPLEMENTED | — | 帧中伪造 source_domain/log 来源/目标拥有者；第三域伪造回执 |
| A05 | UNIMPLEMENTED | — | 重启、重复 attach、滚动更新后尝试旧端点和旧代际回执 |
| A06 | UNIMPLEMENTED | — | stdout/stderr 大量 JSON、伪协议帧、非 JSON/截断行 |
| A07 | UNIMPLEMENTED | — | M4/M5 静态正反例：三语言跨域私有导入、直接 SQLite、专用端点、C4 明确路径；合法公共 SDK/第三方库 |
| A08 | UNIMPLEMENTED | — | 核心表和域表列漂移、缺失或非法历史记录；执行 `--check` 与启动路径 |
| A09 | PARTIAL | [owner_lock](../scenarios/cases/owner_lock.py) | 并发打开同一 DB（含规范路径/软链接别名）、索引维护与运行实例冲突；崩溃后重新取得所有权 |
| A10 | UNIMPLEMENTED | — | 独立两内核实例、相同域名、不同 DB/root/端点 |
| B01 | UNIMPLEMENTED | — | 三语言注册正常契约，多 handler、多 message_type、多版本示例 |
| B02 | UNIMPLEMENTED | — | 批次含一个非法 handler；重复名/类型、空 purpose、错误 version、缺 Schema/example、示例不合法 |
| B03 | UNIMPLEMENTED | — | 注册数量 128、类型数量 32、名称 128 UTF-8 字节、声明 1 MiB 的界前/界上/界后值 |
| B04 | UNIMPLEMENTED | — | Schema 16 KiB、32 层、512 展开节点边界；本地引用、循环/动态引用、嵌套 `$id`、高复杂 regex |
| B05 | PARTIAL | [admission](../scenarios/cases/admission.py) | params 不是对象、非法 data、错误消息类型、未知字段/缺失字段、null 与缺失区分、合法 JSON 原始值 |
| B06 | PARTIAL | [admission](../scenarios/cases/admission.py) | handler 返回错误结构、DomainExecutionFailed、未处理异常；副作用后返回非法成功值 |
| B07 | UNIMPLEMENTED | — | 同一显式扇出混合合法、无效、不同契约目标 |
| B08 | UNIMPLEMENTED | — | 动态注册/注销与并发调用；候选使用不同 Schema，旧调用晚回结果 |
| B09 | UNIMPLEMENTED | — | SDK/原始 IPC/Control Pipe/CLI 离线内置 discovery：directory/full、scope、exact AND 过滤、inactive、message_type |
| B10 | UNIMPLEMENTED | — | discovery 空结果、非法过滤器、3 MiB 响应预算、候选和 draining 查询 |
| B11 | UNIMPLEMENTED | — | CLI 示例含单双引号、反斜杠、Unicode、嵌套 JSON；POSIX shell/受支持 PowerShell 7.3+ |
| C01 | PARTIAL | [load](../scenarios/cases/load.py) | 每种投递策略的正常单目标全链路；请求与 send/wait 两种 API |
| C02 | UNIMPLEMENTED | — | 扇出含重复目标，混合合法/非法与三种策略 |
| C03 | UNIMPLEMENTED | — | 同来源代际同正 seq 并发重复、已完成重复、相同 seq 不同请求 |
| C04 | UNIMPLEMENTED | — | 2048 去重窗口边界，逐出后旧 seq，序号空洞、倒退、高水位 |
| C05 | UNIMPLEMENTED | — | Ephemeral 在途重复、终态回收后同 seq、seq=0、混合扇出子回收 |
| C06 | UNIMPLEMENTED | — | 不同域同 seq、同域新代际同 seq、宿主重启同 seq |
| C07 | UNIMPLEMENTED | — | 重复 Received/Started/Completed，倒退、提前/非法状态、伪造终态 |
| C08 | PARTIAL | [admission](../scenarios/cases/admission.py) | 目标不存在、未 Active、刚停止、注册/注销竞争、同名新代际 |
| C09 | UNIMPLEMENTED | — | 发送端断开，已交付请求继续执行；终态回执不可达 |
| C10 | UNIMPLEMENTED | — | 目标异常退出前已经写出完整终态，IPC 缓冲未读；与显式 stop/restart 对照 |
| C11 | UNIMPLEMENTED | — | 源/目标断开同时发生，生命周期控制从本域发起，并发对方控制 |
| C12 | UNIMPLEMENTED | — | Volatile/Ephemeral 临时传输、终态结果回收、宿主重启 |
| C13 | UNIMPLEMENTED | — | 原始协议帧分片/合并、CRLF、合法 Unicode、非法 UTF-8/JSON、超长无换行及合法边界 |
| D01 | UNIMPLEMENTED | — | CP02 全部子切点：事务未提交时故障或进程崩溃 |
| D02 | UNIMPLEMENTED | — | 接收提交后、发送方收到 Sent 前宿主退出；源断开但宿主存活对照 |
| D03 | UNIMPLEMENTED | — | CP03 物理写前、部分写、写完/flush 后但未 Received 崩溃 |
| D04 | UNIMPLEMENTED | — | CP04 Received 与 Started 事务及发布切点故障 |
| D05 | PARTIAL | [crash](../scenarios/cases/crash.py) | CP05 副作用前/后内核或目标强杀、处理器回包前强杀 |
| D06 | UNIMPLEMENTED | — | CP06 终态事务逐步失败/崩溃：live 删除、outbox 删除、audit 插入及 commit |
| D07 | UNIMPLEMENTED | — | CP07 已提交成功后发送回执失败、部分发送、控制帧待写清除失败 |
| D08 | PARTIAL | [crash](../scenarios/cases/crash.py) | PR #20：真实 Started 后 SIGKILL；重启两次；存在 audit 终态但无 live 行的 orphan deliver |
| D09 | UNIMPLEMENTED | — | CP08 恢复事务执行中再次杀内核/模拟写失败，之后恢复正常介质 |
| D10 | UNIMPLEMENTED | — | 账本接收/推进/终态真实 SQLITE_FULL、BUSY/LOCKED、IOERR、只读；故障解除再合法提交 |
| D11 | UNIMPLEMENTED | — | 非法状态、损坏 JSON、坏 outbox frame/priority/delivery ID、损坏索引；正常历史对照 |
| D12 | UNIMPLEMENTED | — | 大历史账本（10万、100万条分档），重启、按 message_id/logical_id 查完整结果 |
| D13 | UNIMPLEMENTED | — | 持久化失败同时源回执不可达、随后该源同会话重复/重启 |
| D14 | UNIMPLEMENTED | — | 两实例竞争库所有权 + 第一实例故障恢复 + 并发重复启动 |
| E01 | UNIMPLEMENTED | — | 目标域读速率降到 1/10、暂停读取、恢复读取；Durable 信封溢出内存窗口 |
| E02 | UNIMPLEMENTED | — | Volatile/Ephemeral 的同等慢读压力，跨内存窗口进入临时文件 |
| E03 | UNIMPLEMENTED | — | 12 MiB 合法存储查询结果（非分页路径）、1500 条非观察积压及其邻界；观察流同时拥塞 |
| E04 | UNIMPLEMENTED | — | 控制回执出口饱和，业务信封积压；持久 DB 与临时卷分别耗尽 |
| E05 | UNIMPLEMENTED | — | 慢/不读目标被 stop/kill；故障后新同名代际接入 |
| E06 | UNIMPLEMENTED | — | 源不读回执、SDK 停止消费、已知结果未 forget；然后断开 |
| E07 | UNIMPLEMENTED | — | 长 handler、同步卡死域、CPU 密集域、异常洪泛域并存；其他域低速探针 |
| E08 | UNIMPLEMENTED | — | SQLite 长写锁、长分页/日志导入与无关内核查询同时发生 |
| E09 | UNIMPLEMENTED | — | FD/句柄/线程/域数等实际内部预算前后；资源不足后释放并接入 |
| E10 | UNIMPLEMENTED | — | 逐轮 10k/100k/1M 业务消息，停止负载、排空、再次负载 |
| F01 | PARTIAL | [storage](../scenarios/cases/storage.py) | CRUD、存在/不存在记录、重复插入/upsert、patch/整体替换、合法 JSON null |
| F02 | UNIMPLEMENTED | — | 跨域只读查询、跨域插入/更新/删除、本域合法写入 |
| F03 | UNIMPLEMENTED | — | 并发写同一 ID 与不同 ID、跨域混合并发、读写交错 |
| F04 | UNIMPLEMENTED | — | JSON 过滤：缺失/null、布尔/整数/浮点、对象/数组、Unicode/字面键、data/params 任一列匹配、多键组合 |
| F05 | UNIMPLEMENTED | — | 无索引、索引构建后、删除索引、字段新出现于另一列；维护中止后重试 |
| F06 | UNIMPLEMENTED | — | CP12 记录写入、字段登记及 commit 前后故障；索引构建失败、磁盘恢复 |
| F07 | UNIMPLEMENTED | — | 分页所有排序列/类型/方向，重复排序值与 record_id tie-break；静态数据遍历 |
| F08 | UNIMPLEMENTED | — | 1/2000 limit 边界、2 MiB 结果预算、超大单条、2 MiB 附近的完整游标 |
| F09 | UNIMPLEMENTED | — | 损坏/篡改 cursor、换域/过滤/排序使用、另一独立 DB；同库重启及完整 DB 副本 |
| F10 | UNIMPLEMENTED | — | 页间插入、删除、修改排序键/过滤成员、翻页时并发修改 limit |
| F11 | UNIMPLEMENTED | — | 损坏 params/data，patch/查询/索引维护；合法 null 与显式替换对照 |
| F12 | UNIMPLEMENTED | — | 字段发现待处理额度 64 前后、索引稀疏匹配、深层分页 |
| G01 | UNIMPLEMENTED | — | 各 SDK 正常创建、覆盖、get/list/delete；0 字节、小文件、8 MiB、256 MiB 分档 |
| G02 | UNIMPLEMENTED | — | Python/Node vfs 拦截关闭归档；Rust 显式 staging/put；Rust Drop 未 put |
| G03 | UNIMPLEMENTED | — | A 域创建，B 域跨域 get/list/delete；B 尝试以 A 身份 put |
| G04 | UNIMPLEMENTED | — | 路径规范、非法路径、同名不同 owner、重复覆盖、特殊字符 |
| G05 | UNIMPLEMENTED | — | CP14 staging 写失败/半写、关闭前域异常退出、索引提交前后宿主退出 |
| G06 | UNIMPLEMENTED | — | rename/stat/unlink 故障、缺物理文件、磁盘满、权限拒绝，随后恢复 |
| G07 | PARTIAL | [objects](../scenarios/cases/objects.py) | put 成功后重启域/内核，重复 get/list；域卸载、历史消息清理 |
| G08 | UNIMPLEMENTED | — | 三语言互发 `__atelier_file__` 引用；大文件通过引用而非 IPC 内容；同一路径不同 owner |
| G09 | UNIMPLEMENTED | — | put 结果未知、调用者保留 staging 后读取权威状态；并发 put/get/delete 同路径 |
| H01 | UNIMPLEMENTED | — | 普通结构化日志、stdout/stderr、console_only/ephemeral；并发多域 |
| H02 | UNIMPLEMENTED | — | 主库持写锁时产生至少 12,500 条普通日志；解锁、flush、查询 |
| H03 | UNIMPLEMENTED | — | CP13 每个切点：缓冲 commit、导入事务、游标、缓冲清除前后崩溃/写失败 |
| H04 | UNIMPLEMENTED | — | 日志缓冲卷耗尽、主库不可写、flush 超时；恢复后继续 |
| H05 | UNIMPLEMENTED | — | 日志分页 before_id/limit 1..2000、过滤改变、2 MiB 预算及单条超限；并发追加 |
| H06 | UNIMPLEMENTED | — | Progress：running/completed/failed/cancelled、state 优先于 done、非法状态、同 key 不同域/代际、域退出/滚动 |
| H07 | UNIMPLEMENTED | — | 四类系统流订阅/取消：callback 先注册/后注册、同名业务 message_type |
| H08 | UNIMPLEMENTED | — | 慢/不读订阅者、超大观察事件、高频遥测/通知，与业务负载叠加 |
| H09 | UNIMPLEMENTED | — | QueryObserver 反复读取大历史、QueryRuntime/其他只读内置查询 |
| H10 | UNIMPLEMENTED | — | 订阅初始镜像、注册/停止/故障/自动重启/成功或失败滚动更新；迟到旧状态 |
| H11 | UNIMPLEMENTED | — | 饱和观察队列期间多次状态切换，恢复读取，随后内核重启 |
| H12 | UNIMPLEMENTED | — | 计数器及速率采样、同实例差分、实例重启、观察事件丢失 |
| H13 | UNIMPLEMENTED | — | Telemetry 调用者自定义消息类型、保留控制类型；Notify 的原始 data、severity、params、订阅者断开 |
| H14 | UNIMPLEMENTED | — | QueryObserver 按 message_id/target/source_domain 过滤、limit 默认100/上限1000；Node 透传 snake_case，错误 camelCase 对照 |
| J01 | UNIMPLEMENTED | — | Start/Stop/Restart/Update/attach/detach 正常路径、对不存在域及重复操作 |
| J02 | UNIMPLEMENTED | — | 启动程序不存在、启动后立即退出、连接一半、注册失败、on_start 失败、候选不 ready |
| J03 | PARTIAL | [rolling](../scenarios/cases/rolling.py) | 正常注册、应用 ready 延迟，候选换用不同路由与契约；持续调用 |
| J04 | PARTIAL | [rolling](../scenarios/cases/rolling.py) | 候选注册后故障、ready 前故障、切换前后故障；反复滚动成功/失败 |
| J05 | UNIMPLEMENTED | — | 文件装配无 spec update 重读配置；文件删除域/无法读取/非法新配置 |
| J06 | UNIMPLEMENTED | — | 动态域无 spec update、零域宿主无启动文件；显式 spec 更新 |
| J07 | UNIMPLEMENTED | — | 并发 stop/restart/update/detach、同域及不同域组合；域内发起自生命周期控制 |
| J08 | UNIMPLEMENTED | — | kill/wait/join 延迟与 OS wait Interrupted/其他错误 |
| J09 | UNIMPLEMENTED | — | 子域 IPC EOF 后进程继续运行、发送失败、进程自然退出、尾部回执缓冲 |
| J10 | UNIMPLEMENTED | — | auto_restart 开/关、最大次数、重启延迟、故障循环、停止期间禁止重启 |
| J11 | UNIMPLEMENTED | — | 内核正常关闭/Drop 与后台任务交错、关闭中尝试新生命周期命令 |
| J12 | UNIMPLEMENTED | — | Linux 内核异常退出：同原始进程组后代、业务进程 SIGSTOP、守护初始化失败；Windows Job Object 对等路径 |
| J13 | UNIMPLEMENTED | — | macOS 主动停域、Windows `windows_job=false`、Linux 已离组后代 |
| J14 | UNIMPLEMENTED | — | 连续 attach→update→detach 1,000 轮，混合失败候选；检查资源与域镜像 |
| K01 | UNIMPLEMENTED | — | 真实 TCP 双端口、多域并发，公开监听与内部 loopback，启动延迟 |
| K02 | UNIMPLEMENTED | — | 公开端口冲突、重复名、非法地址/端口、运行中增删或变更绑定 |
| K03 | UNIMPLEMENTED | — | 滚动期间持续短连接与长连接，候选成功换代 |
| K04 | UNIMPLEMENTED | — | 多端口部分切换失败、候选进程故障；在受控切点和真实 TCP 上复核 |
| K05 | UNIMPLEMENTED | — | 杀死 relay；当前后端保持；故障后新连接恢复 |
| K06 | UNIMPLEMENTED | — | Stop/Restart/Detach/宿主退出；端口无后端、再次接入、外部重绑端口 |
| K07 | PARTIAL | [control_auth](../scenarios/cases/control_auth.py) | Control Pipe 无/错误 token、未 hello、合法 token；第二连接竞争、断开重连 |
| K08 | UNIMPLEMENTED | — | Control Pipe 4 MiB 界值、坏 JSON、无换行超限、未知 op、错误 spec/ID |
| K09 | UNIMPLEMENTED | — | 业务 CLI/HTTP 调用（按当前发布版启用方式），非法目标/类型/请求/结果，客户端中途断开 |
| K10 | UNIMPLEMENTED | — | 多实例 CLI、实例 DB/config 错误、控制端点不存在；并发 update 及查询 |
| L01 | UNIMPLEMENTED | — | 3×3 SDK 源→目标组合，正常、扇出、失败与三投递策略 |
| L02 | UNIMPLEMENTED | — | 本地 timeout/cancel：尚未提交、提交后未获 ID、已获 ID、终态前后 |
| L03 | UNIMPLEMENTED | — | request 自有结果槽与 send/wait 已知 ID；并发等待、超时后再等、forget、消费失败终态 |
| L04 | UNIMPLEMENTED | — | 初始回执迟到、孤儿关联 4096 前后、未匹配回执、未知状态、坏帧 |
| L05 | UNIMPLEMENTED | — | shutdown/EOF/读写故障、关闭后再 send/request、传输中断 |
| L06 | UNIMPLEMENTED | — | 无默认时限的正常长请求、显式短超时、目标恢复 |
| L07 | UNIMPLEMENTED | — | 大量回调、慢同步回调、回调异常、日志/观察订阅、SDK 生命周期钩子 |
| L08 | UNIMPLEMENTED | — | 使用 wheel/tgz/crate 实际安装后独立启动；文档示例、版本不匹配/旧 SDK 注册 |
| M01 | UNIMPLEMENTED | — | Durable 负载 + 目标慢读 + 主库锁 + 观察饱和 + 无关探针 |
| M02 | UNIMPLEMENTED | — | 滚动更新 + 并发跨语言调用 + 旧代际迟到回执 + 候选失败 |
| M03 | UNIMPLEMENTED | — | 正在导入日志 + C4 写入 + Durable 终态提交 + 宿主强杀并恢复 |
| M04 | UNIMPLEMENTED | — | 磁盘耗尽 + 业务写/临时溢出/日志缓冲 + 进程退出 + 空间恢复 |
| M05 | UNIMPLEMENTED | — | 源断连、目标断连、内核重启交错（含连续重启）；多个域与三策略混合 |
| M06 | UNIMPLEMENTED | — | 随机合法操作序列（调用、存储、生命周期、订阅、文件）+ 单故障注入 |
| M07 | UNIMPLEMENTED | — | 两故障及三故障高风险组合 + 重复故障期间恢复再次失败 |
| M08 | UNIMPLEMENTED | — | CPU 配额/调度压力、短暂停顿、墙钟前后跳、相同时间戳、长历史和高并发 |
| M09 | UNIMPLEMENTED | — | VM 强制断电（若可用受控宿主）、恢复镜像，与 SIGKILL 结果区分 |
| M10 | UNIMPLEMENTED | — | 72 小时混合负载、随机故障及周期性排空 |
| M11 | UNIMPLEMENTED | — | 30 天真实应用型负载 + 可控换代、重启及恢复；只用隔离测试应用 |

## Interrupted work

A subsequent working session reported successful PR #20 crash regression, raw-wire identity/dedup/policy tests, SQLite abort injection, target-process fault and backpressure samples. Their implementation and complete evidence are not present at this baseline. Do not count them as implemented or published; recover exact sources and evidence if available, otherwise rebuild and re-execute.
