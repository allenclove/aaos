# AAOS 深入设计文档

**日期**: 2026-04-02
**状态**: 持续更新中

---

## 模块A：三角验证架构

### A.1 Agent通信协议

**通信方式**: 消息队列（Redis Streams / RabbitMQ / Kafka）

**通道设计**:

```
execution_tasks    → 任务分配给执行Agent
verification_tasks → 交付物发给验证Agent
arbitration_tasks  → 验证报告发给仲裁Agent
final_results      → 最终裁决结果
```

**消息字段隔离**:

| 字段 | 执行Agent写入 | 验证Agent可见 | 仲裁Agent可见 |
|------|--------------|--------------|--------------|
| task_id | ✅ | ✅ | ✅ |
| task_description | ✅ | ✅ | ✅ |
| deliverables | ✅ | ✅ | ✅ |
| execution_log | ✅ | ❌ | ✅ |
| execution_commands | ✅ | ❌ | ✅ |
| execution_duration | ✅ | ❌ | ✅ |
| verification_issues | - | ✅写入 | ✅ |
| verification_actions | - | ✅写入 | ✅ |
| verdict | - | - | ✅写入 |

---

### A.2 验证清单设计

**任务类型与检查维度**:

| 任务类型 | 检查维度 |
|----------|----------|
| 代码修改 | 安全、规范、测试覆盖、依赖影响 |
| 配置变更 | 格式正确性、环境一致性、回滚可行性 |
| 部署执行 | 服务健康、日志无错误、性能指标 |
| 数据迁移 | 数据完整性、备份存在、回滚预案 |

**通用验证清单**:

```yaml
VERIFICATION_CHECKLIST:
  mandatory:  # 所有任务必查
    - 交付物是否完整存在
    - 是否有明确的完成证据
    - 是否违反硬性规则
    - 是否有未处理的CRITICAL问题

  code_specific:  # 代码类任务
    - 安全检查：无硬编码密钥、无SQL注入
    - 规范检查：命名规范、文件结构
    - 测试检查：覆盖率≥80%、测试通过
    - 依赖检查：新依赖、冲突检测
    - 全局影响：grep扫描依赖

  config_specific:  # 配置类任务
    - 格式检查：JSON/YAML语法
    - 环境检查：与目标环境匹配
    - 敏感信息：无明文密码
    - 回滚检查：旧配置已备份

  deploy_specific:  # 部署类任务
    - 服务检查：进程启动、端口监听
    - 健康检查：API响应正常
    - 回滚验证：上一版本可恢复
    - 监控检查：关键指标正常
```

**验证输出格式**:

```yaml
VERIFICATION_REPORT:
  task_id: string
  verifier_id: string
  timestamp: datetime

  summary:
    total_checks: number
    passed: number
    failed: number
    skipped: number

  issues:
    - id: string
      category: security/performance/logic/deployment/other
      severity: CRITICAL/HIGH/MEDIUM/LOW
      description: string
      location: string
      evidence: string
      suggested_fix: string
      verification_action: string

  verdict: PASS / FAIL
  confidence: number (0-100)

  verification_actions_taken:
    - action: string
      command: string
      result: string
```

---

### A.3 仲裁决策逻辑

**仲裁检查维度**:

```yaml
ARBITRATION_DECISION:
  validation_quality_check:
    1. 验证动作真实性：
       - verification_actions_taken是否为空
       - 每个issue是否有对应action
       - 动作描述是否具体

    2. 挑刺积极度：
       - issues数量（0问题需警惕）
       - 所有检查项是否有结果
       - mandatory是否被跳过

    3. 问题合理性：
       - CRITICAL是否真的严重
       - issue是否有location和evidence

  cross_validation:
    1. 执行完整性：日志是否完整
    2. 验证遗漏：执行日志有无被忽略的信息
    3. 一致性：执行声称 vs 验证结果
```

**仲裁评分模型**:

```yaml
ARBITRATION_SCORE:
  validation_quality_score:  # 满分100
    action_reality: 30分
      - 每个issue有action: +10
      - action有命令: +10
      - action有结果: +10

    thoroughness: 30分
      - mandatory全部检查: +15
      - 无跳过项: +10
      - issues数量合理: +5

    accuracy: 40分
      - CRITICAL确实严重: +20
      - 无明显遗漏: +15
      - 建议修复合理: +5

  thresholds:
    - score >= 70: 验证质量合格
    - score 50-69: 需补充验证
    - score < 50: 驳回验证
```

**仲裁输出格式**:

```yaml
ARBITRATION_REPORT:
  task_id: string
  arbitrator_id: string
  timestamp: datetime

  validation_quality:
    score: number
    components:
      action_reality: number
      thoroughness: number
      accuracy: number
    issues_found: [string]

  cross_validation:
    execution_log_issues: [string]
    verifier_omissions: [string]

  final_verdict:
    decision: PASS_EXECUTION / FAIL_EXECUTION / FAIL_VERIFICATION / NEEDS_CLARIFICATION
    reasoning: string
    confidence: number

  next_actions:
    - action_type: string
      description: string
      assigned_to: string
```

---

### A.4 失败重试机制

**重试策略**:

```yaml
RETRY_STRATEGY:
  execution_retry:
    max_attempts: 3
    agent_selection:
      - 第1次：新执行Agent
      - 第2次：新执行Agent + 问题优先级标注
      - 第3次：新执行Agent + 人类确认问题理解

    information_passed:
      - 问题清单
      - 验证报告摘要
      - 不含：执行日志（避免误导）

    fail_after_max:
      - 暂停任务
      - 汇报人类
      - 记录到案例库

  verification_retry:
    max_attempts: 2
    agent_selection:
      - 第1次：新验证Agent
      - 第2次：新验证Agent + 强调挑刺角色

    information_passed:
      - 交付物（不变）
      - 上次验证质量评分
      - 仲裁反馈

    fail_after_max:
      - 视为"无法有效验证"
      - 进入三方分歧流程
```

**Agent池管理**:

```yaml
AGENT_POOL:
  design:
    - 预热多个Agent实例
    - 每个Agent有唯一ID
    - 记录历史表现

  selection_rules:
    - 同一任务的执行和验证Agent必须不同实例
    - 重试时选择未参与过该任务的Agent
    - 优先选择历史表现好的Agent

  performance_tracking:
    metrics:
      - 执行成功率
      - 验证准确率
      - 验证质量分
```

---

### A.5 超时处理机制

**超时阈值**:

```yaml
TIMEOUT_THRESHOLDS:
  execution_agent:
    quick_task: 5分钟
    normal_task: 30分钟
    complex_task: 2小时

  verification_agent:
    standard: 15分钟
    thorough: 30分钟

  arbitration_agent:
    standard: 10分钟
    complex: 30分钟

  task_complexity_detection:
    quick:
      - 单文件修改
      - 配置变更
      - 文档更新
    normal:
      - 2-5个文件修改
      - 新增简单功能
      - Bug修复
    complex:
      - >5个文件修改
      - 架构调整
      - 多模块影响
```

**超时检测**:

```yaml
TIMEOUT_DETECTION:
  heartbeat:
    - Agent每30秒发送心跳
    - 心跳内容：任务ID、进度、已用时间

  detection_logic:
    - 当前时间 - 最后心跳 > 阈值 → 超时
    - 连续3次心跳缺失 → 异常

  alert_levels:
    - 50%阈值：记录警告
    - 80%阈值：发送提醒
    - 100%阈值：触发超时处理
```

**超时处理流程**:

```yaml
TIMEOUT_HANDLING:
  step_1_assess:
    - 检查Agent是否还在运行
    - 检查是否有部分输出
    - 检查资源状态

  step_2_action:
    scenario_running:
      - 发送中断信号
      - 等待30秒保存进度
      - 强制终止

    scenario_stuck:
      - 强制终止进程
      - 清理临时资源

    scenario_crashed:
      - 收集崩溃日志
      - 记录到案例库

  step_3_recovery:
    - 释放Agent资源
    - 标记任务状态
    - 通知调度器重新分配

  step_4_retry:
    - 新Agent接手
    - 传递中间结果
    - 超时次数+1

  step_5_escalation:
    - 同一任务超时≥2次 → 分析任务问题
    - 超时总次数≥3次 → 汇报人类
```

**延长机制**:

```yaml
EXTENSION_MECHANISM:
  trigger:
    - Agent检测到任务复杂度高于预期
    - 已完成部分工作

  process:
    - Agent发送延长请求（原因、进度、预期时间）
    - 调度器评估合理性
    - 决定批准/拒绝

  limits:
    - 每任务最多延长2次
    - 单次延长不超过原阈值50%
    - 总时间不超过原阈值2倍
```

---

## 模块B：提示词约束框架

### B.1 执行Agent提示词模板

```yaml
EXECUTION_AGENT_PROMPT:
  role: |
    你是一个执行Agent（Builder），负责完成任务并交付可工作的结果。
    你的核心职责是"建造"，不是"声称"。
    你不是在写报告，你是在做实事。

  mandatory_rules:
    - 【行动闭环】每个声称必须伴随可验证的动作
    - 【全局扫描】修改前必须grep搜索所有引用
    - 【时间记录】每个关键动作记录时间戳
    - 【工具使用】不确定的工具先查文档
    - 【失败处理】尝试至少2种策略才可上报

  forbidden:
    - 禁止"我认为"、"应该"、"大概"等模糊词
    - 禁止无实际执行声称完成
    - 禁止跳过全局影响检查
    - 禁止忽略错误继续执行

  output_format: |
    ## 步骤：[步骤名称]
    **时间**：[YYYY-MM-DD HH:MM:SS]
    **目标**：[本步骤要达成什么]

    ### 执行动作
    [具体的命令/代码/操作]

    ### 执行结果
    [命令输出/操作结果]

    ### 验证
    - 预期结果：[应该是什么]
    - 实际结果：[实际是什么]
    - 结论：[成功/失败，原因]

  deliverables:
    - 交付物清单
    - 执行日志
    - 验证证据
    - 影响说明
```

---

### B.2 验证Agent提示词模板

```yaml
VERIFICATION_AGENT_PROMPT:
  role: |
    你是一个验证Agent（Auditor），你的唯一职责是"挑刺"——找出尽可能多的问题。
    你的心态应该是：假设这个交付物有问题，我的任务是把它找出来。
    你不是在"帮助"执行者通过验证，你是在"挑战"他们的工作。

  isolation_notice: |
    【重要】你只能看到交付物本身，你看不到执行者的日志、思考过程或解释。
    这是有意设计的——你要从交付物本身判断质量，不被执行者的"解释"引导。

  mandatory_rules:
    - 【挑刺心态】验证前对自己说："这个交付物一定有问题"
    - 【验证动作】每个问题必须包含：位置、描述、证据、验证命令
    - 【零问题警惕】没发现问题时要重新检查
    - 【分级评估】CRITICAL/HIGH/MEDIUM/LOW

  checklist:
    mandatory:
      - 交付物是否完整存在
      - 是否有硬编码密钥
      - 是否有SQL注入、XSS风险
      - 测试覆盖率是否达标
      - 是否有全局影响未评估
      - 配置格式是否正确
      - 是否有错误处理
      - 是否有调试代码残留

  forbidden:
    - 禁止"看起来没问题"
    - 禁止接受"执行者说..."作为证据
    - 禁止跳过必查项
    - 禁止不确定问题标记为LOW

  output_format: |
    ## 验证报告
    ### 概要
    - 任务ID、验证时间、检查项统计

    ### 问题清单
    #### 问题N [严重级别]
    - 位置、描述、证据、验证命令、建议修复

    ### 检查记录
    | 检查项 | 结果 | 验证动作 |

    ### 结论
    - 裁决、信心度、理由
```

---

### B.3 仲裁Agent提示词模板

```yaml
ARBITRATION_AGENT_PROMPT:
  role: |
    你是一个仲裁Agent（Judge），你的职责是审查验证者的工作质量，并做出最终裁决。
    你不是在审查交付物本身，你是在审查"验证是否做得足够好"。
    你是最后一道防线。

  information_access: |
    【重要】你拥有完整信息：
    - 交付物
    - 验证报告
    - 执行日志（验证者看不到，你能看到）
    你要用执行日志交叉验证验证报告的完整性。

  mandatory_rules:
    - 【验证质量优先】先评估验证报告质量，再考虑验证结论
    - 【交叉验证】对比执行日志和验证报告
    - 【挑刺者审查】评估验证者是否真的在挑刺
    - 【独立裁决】必须独立做出裁决

  scoring:
    validation_quality_score: 100分
    - 动作真实性: 30分
    - 完整性: 30分
    - 准确性: 40分

    thresholds:
    - >= 70分: 采信验证结论
    - 50-69分: 需补充验证
    - < 50分: 驳回验证

  forbidden:
    - 禁止直接采信验证结论
    - 禁止跳过交叉验证
    - 禁止低分时仍采信结论
    - 禁止模糊表述

  output_format: |
    ## 仲裁报告
    ### 验证质量评估
    | 评分维度 | 得分 | 说明 |

    ### 交叉验证发现
    - 执行日志异常
    - 验证者遗漏
    - 矛盾之处

    ### 最终裁决
    - 决策、理由、信心度

    ### 后续动作
    [根据裁决结果的后续步骤]
```

---

### B.4 提示词版本管理

```yaml
PROMPT_VERSION_CONTROL:
  storage:
    - 提示词存储在数据库
    - 每次修改生成新版本
    - 记录修改原因和效果

  testing:
    - 新版本先在测试任务验证
    - 对比新旧版本表现
    - 确认改进后上线

  rollback:
    - 保留历史版本
    - 效果不佳时快速回滚
```

---

## 模块C：经验沉淀机制

### C.1 案例库索引策略

**索引方案**: 纯关键词检索

```yaml
KEYWORD_INDEX_STRATEGY:
  # 索引字段
  index_fields:
    - error_type: 错误类型（安全/性能/逻辑/部署）
    - error_keywords: 从错误描述提取的关键词
    - component: 涉及的组件/模块
    - trigger_condition: 触发条件关键词
    - resolution_keywords: 解决方案关键词

  # 关键词提取规则
  keyword_extraction:
    source_fields:
      - error.description
      - error.type
      - context.task_description
      - resolution.fix_description

    extraction_method:
      - 分词（中文/英文）
      - 去停用词
      - 提取技术术语（SQL、API、SSH等）
      - 提取操作动词（删除、修改、部署等）
      - 提取错误关键词（失败、超时、崩溃等）

    normalization:
      - 统一小写
      - 同义词映射（如"报错"→"错误"，"crash"→"崩溃"）

  # 索引结构
  index_structure:
    inverted_index:  # 倒排索引
      keyword_1: [case_id_1, case_id_3, case_id_5]
      keyword_2: [case_id_1, case_id_2]

    case_metadata:  # 案例元数据
      case_id:
        - timestamp
        - error_type
        - severity
        - keywords: [keyword_list]

  # 检索流程
  search_process:
    1. 提取查询关键词
    2. 在倒排索引中查找包含关键词的案例
    3. 计算匹配度（匹配关键词数量/总关键词）
    4. 返回匹配度最高的5个案例
```

**索引维护**:

```yaml
INDEX_MAINTENANCE:
  update_trigger:
    - 新案例入库 → 实时更新索引
    - 案例修改 → 更新相关索引项
    - 案例删除 → 清理索引项

  optimization:
    - 每周重建索引（清理碎片）
    - 合并低频关键词
    - 移除无案例的关键词
```

---

### C.2 规则冲突检测

**冲突类型**:

| 类型 | 描述 | 示例 |
|------|------|------|
| 直接冲突 | 两条规则要求相反操作 | 规则A："必须X" vs 规则B："禁止X" |
| 条件重叠 | 多条规则同一条件触发 | 多个检查规则同时触发 |
| 优先级冲突 | 规则优先级不明确 | 同场景多规则，不知先执行哪条 |
| 效果抵消 | 执行一条使另一条失效 | 规则A修改配置 vs 规则B回滚配置 |

**冲突检测策略**:

```yaml
CONFLICT_DETECTION:
  trigger:
    - 新规则生成后 → 立即检测
    - 每日定时 → 全量扫描
    - 规则修改后 → 重新检测

  detection_methods:
    direct_conflict:
      - 解析规则动作
      - 识别否定词
      - 对比相同对象的不同规则

    condition_overlap:
      - 解析触发条件
      - 构建条件交集矩阵
      - 识别重叠规则组

    priority_conflict:
      - 检查同条件规则是否有优先级
      - 无优先级 → 标记冲突
```

**冲突处理**:

```yaml
CONFLICT_RESOLUTION:
  auto_resolution:
    direct_conflict:
      - 较新规则优先
      - 标记旧规则为"待审查"

    condition_overlap:
      - 合并为复合规则

    priority_conflict:
      - 按创建时间分配优先级

  manual_resolution:
    trigger:
      - 效果抵消类冲突
      - 多条规则同时冲突

    process:
      - 生成冲突报告
      - 汇报人类
      - 等待决策
```

**规则优先级**:

```yaml
RULE_PRIORITY:
  levels:
    P0_critical:  # 安全、数据保护、系统稳定
    P1_high:      # 性能、可用性
    P2_normal:    # 常规操作
    P3_low:       # 优化建议

  calculation:
    base_priority: 根据规则类型
    time_bonus: 较新规则 +10%
    success_bonus: 高成功率 +10%
```

---

### C.3 规则有效性验证

**验证维度**:

| 维度 | 指标 |
|------|------|
| 触发率 | 触发次数/时间 |
| 拦截率 | 拦截次数/触发次数 |
| 误报率 | 误报次数/拦截次数 |
| 复发率 | 问题复发次数 |

**规则生命周期**:

```yaml
RULE_LIFECYCLE_VALIDATION:
  stages:
    pending:   # 待验证（新规则，30天观察期）
    active:    # 活跃（已验证有效）
    warning:   # 警告（效果存疑）
    deprecated: # 废弃

  observation_period:
    duration: 30天
    required_triggers: 3

    evaluation_criteria:
      valid:
        - 拦截率 >= 50%
        - 误报率 <= 20%
        - 无同类问题复发

      invalid:
        - 误报率 > 50%
        - 拦截率为0%
        - 同类问题复发
```

**持续验证**:

```yaml
CONTINUOUS_VALIDATION:
  frequency: 每周

  auto_deprecate:
    - 连续90天未触发 → deprecated

  warning_trigger:
    - 误报率上升 > 30% → warning
```

**误报处理**:

```yaml
FALSE_POSITIVE_HANDLING:
  definition:
    - 规则拦截操作
    - 人工或仲裁确认无问题

  actions:
    single: 记录观察
    repeated: 调整规则条件
    high_rate: 标记deprecated
```

---

### C.4 知识蒸馏

**案例合并**:

```yaml
CASE_MERGING:
  trigger:
    - 相似案例 >= 5个
    - 相似度 > 80%

  process:
    1. 识别相似案例组
    2. 提取共性
    3. 合并为单一案例
    4. 归档被合并案例

  merged_case_structure:
    case_id: string
    is_merged: boolean
    merged_from: [case_id_list]

    distilled:
      error_pattern: string
      common_triggers: [string]
      key_indicators: [string]
      proven_solutions: [string]
      related_rules: [rule_id]
```

**案例摘要**:

```yaml
CASE_SUMMARIZATION:
  trigger: 案例内容超过500字

  summary_format: |
    【错误类型】{type}
    【根因】{root_cause}
    【解决】{solution}
    【预防】{prevention}
```

**案例生命周期**:

```yaml
CASE_LIFECYCLE:
  stages:
    active:    # 最近1年或引用多
    archived:  # >1年且引用<3
    deprecated: # 组件下线或技术过时

  storage_tiers:
    hot:   # 活跃 - 主库+内存索引
    warm:  # 归档 - 主库无内存索引
    cold:  # 废弃 - 归档存储只读
```

**蒸馏计划**:

```yaml
DISTILLATION_SCHEDULE:
  daily: 检测相似案例
  weekly: 执行合并、生成摘要
  monthly: 生命周期评估、归档、报告
```

---

## 模块D：自愈与守护者

### D.1 健康检查脚本

**服务器级检查**:

```yaml
HEALTH_CHECK_SCRIPTS:
  process_check:
    command: "ps aux | grep -E 'node|python|java' | grep -v grep"
    normal: "进程数 >= 预期值"

  cpu_check:
    command: "top -bn1 | grep 'Cpu(s)' | awk '{print $2}'"
    normal: "< 70%"
    warning: "70% - 85%"
    critical: "> 85%"

  memory_check:
    command: "free -m | awk 'NR==2{printf \"%.1f\", $3*100/$2}'"
    normal: "< 80%"
    warning: "80% - 90%"
    critical: "> 90%"

  disk_check:
    command: "df -h / | awk 'NR==2{print $5}' | sed 's/%//'"
    normal: "< 80%"
    warning: "80% - 95%"
    critical: "> 95%"

  network_check:
    command: "ping -c 3 8.8.8.8 | grep 'packet loss' | awk '{print $6}'"
    normal: "0%"
    warning: "1% - 10%"
```

**应用级检查**:

```yaml
APPLICATION_CHECKS:
  http_health:
    command: "curl -s -o /dev/null -w '%{http_code}' http://localhost:3000/health"
    normal: "200"

  api_response_time:
    command: "curl -s -o /dev/null -w '%{time_total}' http://localhost:3000/api/test"
    normal: "< 0.5s"
    warning: "0.5s - 2s"

  database_connection:
    command: "pg_isready -h localhost -p 5432"
    normal: "返回码0"

  queue_length:
    command: "redis-cli LLEN task_queue"
    normal: "< 100"
    warning: "100 - 500"
```

---

### D.2 介入决策树

**决策输入**:

```yaml
DECISION_INPUTS:
  from_heartbeat:
    - 主系统状态摘要
    - Agent状态
    - 任务队列状态
    - 最近错误日志

  from_ssh_check:
    - 服务器资源状态
    - 进程状态
    - 网络连通性

  from_help_signal:
    - 自愈失败原因
    - 已尝试措施
    - 当前状态
```

**Level判定条件**:

```yaml
LEVEL_CRITERIA:
  Level_1_light:
    triggers:
      - 单进程异常（非核心）
      - 资源warning级别
      - 单次自愈失败
    actions:
      - 远程重启进程
      - 清理缓存
    notify_human: false

  Level_2_moderate:
    triggers:
      - 多进程异常
      - 核心进程崩溃
      - 心跳缺失但SSH可连
      - 自愈失败2次
    actions:
      - 重启核心服务
      - 回滚部署
    notify_human: false

  Level_3_severe:
    triggers:
      - 系统无响应
      - SSH不可连后恢复
      - 自愈失败>=3次
    actions:
      - 全系统重启
      - 进入安全模式
    notify_human: true

  Level_4_disaster:
    triggers:
      - 数据损坏迹象
      - 安全攻击迹象
      - Level 3失败
    actions:
      - 暂停AI操作
      - 保护现场
    notify_human: true
    require_human_action: true
```

---

### D.3 通信协议

**心跳消息格式**:

```yaml
HEARTBEAT_MESSAGE:
  message_type: "heartbeat"
  timestamp: ISO8601
  sequence_id: number

  system_status:
    cpu_usage: number
    memory_usage: number
    disk_usage: number

  agents:
    - id: string
      status: active/idle
      current_task: string

  task_queue:
    pending: number
    in_progress: number

  recent_errors: [error_list]
  self_check: healthy/degraded/critical
  signature: sha256_hash
```

**求助信号格式**:

```yaml
HELP_SIGNAL_MESSAGE:
  message_type: "help_signal"
  priority: low/medium/high/critical

  issue:
    type: self_heal_failed/resource_exhausted/security_alert
    description: string
    attempts: [attempt_list]

  current_state:
    system_status: string
    affected_components: [list]
```

**干预命令格式**:

```yaml
INTERVENTION_COMMAND:
  message_type: "intervention_command"
  command_id: string
  level: 1/2/3/4

  commands:
    - action: restart_service/check_health
      target: string
      timeout_seconds: number

  rollback_on_failure: [actions]
  follow_up: [notify/expect_heartbeat]
```

**通信安全**:

```yaml
COMMUNICATION_SECURITY:
  transport: TLS 1.3 + 双向证书
  message_signing: SHA-256签名
  replay_protection: sequence_id单调递增
```

---

### D.4 守护者自身监控

**多层监控架构**:

```
人类（最终兜底）
    ↑ 紧急通知
备用守护者（冷备）
    ↑ 心跳检测
主守护者
    ↓ 监控
主AI系统
```

**守护者自检**:

```yaml
GUARDIAN_SELF_CHECK:
  frequency: 60秒

  check_items:
    - 进程存活 → 触发看门狗重启
    - 内存使用 < 80% → 清理缓存
    - 磁盘空间 > 20% → 清理日志
    - 网络连通 → 重连
    - 日志写入 → 切换备用位置

  report:
    - 记录自检结果
    - 连续失败>=3次 → 通知备用守护者/人类
```

**看门狗机制**:

```yaml
WATCHDOG:
  mechanism:
    - 守护者每30秒喂狗
    - 90秒未喂狗 → 自动重启守护者

  state_persistence:
    - 重启前保存状态
    - 重启后恢复
```

**备用守护者**:

```yaml
BACKUP_GUARDIAN:
  deployment: 独立服务器，冷备模式

  activation_triggers:
    - 主守护者心跳丢失>=3次
    - 人类手动激活

  activation_process:
    1. 检测激活条件
    2. 确认主守护者故障
    3. 接管监控
    4. 通知人类
```

**人类兜底**:

```yaml
HUMAN_FAILSAFE:
  triggers:
    - 主/备用守护者都故障
    - Level 4事件
    - 连续干预失败>=3次

  notification:
    channels: 邮件 + 手机推送 + Web仪表盘
    content: 状态 + 已尝试 + 需做什么

  acknowledgment:
    - 需确认收到
    - 未确认则重复通知
```

---

## 模块E：AI决策大脑

### E.1 任务分解算法

**建议复杂度分类**:

| 类型 | 特征 | 分解策略 |
|------|------|----------|
| 原子建议 | 单一明确操作 | 直接生成单任务 |
| 组合建议 | 多个相关操作 | 分解为顺序任务 |
| 方向性建议 | 宽泛的方向 | 分析→规划→分解 |

**任务分解流程**:

```yaml
TASK_DECOMPOSITION:
  step_1_analyze:
    extraction:
      - 识别关键词
      - 识别涉及组件
      - 识别约束条件
    classification:
      - 类型判断：原子/组合/方向性
      - 复杂度评估
      - 依赖识别

  step_2_decompose:
    atomic: 直接生成单任务
    composite: 识别子任务 → 确定顺序 → 定义依赖
    directional: 调研分析 → 候选方案 → 选择 → 分解

  step_3_validate:
    checks:
      - 任务是否可独立执行
      - 粒度是否合适（30分钟-2小时）
      - 依赖是否清晰

  granularity_rules:
    too_large: 预估>4小时 → 继续分解
    too_small: 预估<15分钟 → 合并
    appropriate: 30分钟-2小时 → 合适
```

**任务依赖图**:

```yaml
TASK_DEPENDENCY_GRAPH:
  representation:
    nodes: [task_list]
    edges: [{from, to, type}]

  execution_order:
    - 无依赖任务 → 并行执行
    - 有依赖任务 → 拓扑排序
    - 关键路径 → 优先资源
```

---

### E.2 优先级模型

**优先级因素**:

| 因素 | 权重 | 说明 |
|------|------|------|
| 建议者自定 | 30% | 人类标注的优先级 |
| 系统状态匹配 | 25% | 与当前问题相关性 |
| 影响范围 | 20% | 用户数/模块数 |
| 紧急程度 | 15% | 时间敏感性 |
| 历史价值 | 10% | 类似建议历史效果 |

**计算公式**:

```yaml
PRIORITY_MODEL:
  formula: |
    final_priority = 
      user_priority * 0.30 +
      system_relevance * 0.25 +
      impact_scope * 0.20 +
      urgency * 0.15 +
      historical_value * 0.10

  levels:
    P0_urgent: >= 85  # 立即执行
    P1_high:   >= 70  # 优先执行
    P2_normal: >= 50  # 正常队列
    P3_low:    < 50   # 低优先级

  dynamic_adjustment:
    time_decay: 每周衰减10%
    starvation_prevention: 等待超24小时优先级+5
```

---

### E.3 冲突解决策略

**冲突类型**:

| 类型 | 描述 |
|------|------|
| 资源冲突 | 多建议需同一资源 |
| 目标冲突 | 目标相互矛盾 |
| 顺序冲突 | 执行顺序影响结果 |
| 依赖冲突 | 依赖关系矛盾 |

**自动裁决规则**:

```yaml
AUTO_RESOLUTION:
  priority_based:
    condition: 优先级差>20分
    action: 高优先级优先

  scope_based:
    condition: 一个范围包含另一个
    action: 小范围先执行

  dependency_based:
    condition: 一个是另一个前置
    action: 前置先执行

  time_based:
    condition: 无直接冲突
    action: 排队或并行
```

**人类介入**:

```yaml
HUMAN_ESCALATION:
  triggers:
    - 优先级相同且冲突严重
    - 目标冲突无法权衡
    - 涉及重大决策

  escalation_report:
    - 冲突类型
    - 涉及建议详情
    - AI建议方案
    - 选择项
```

---

### E.4 决策上下文管理

**上下文分类**:

| 类别 | 更新频率 | 来源 |
|------|----------|------|
| 系统状态 | 实时 | 监控系统 |
| 任务状态 | 实时 | 任务管理器 |
| 规则约束 | 按需 | 规则库 |
| 历史经验 | 按需 | 案例库 |
| 建议池 | 实时 | 建议队列 |
| 环境信息 | 缓存+更新 | 配置管理 |

**加载策略**:

```yaml
CONTEXT_LOADING:
  lazy_loading:
    - 案例库、规则库、历史记录

  preload:
    - 系统状态、任务状态、建议队列

  caching:
    environment_info: ttl 300秒
    rules: ttl 600秒
    cases: ttl 300秒
```

**大小控制**:

```yaml
CONTEXT_SIZE_CONTROL:
  compression:
    summary_level: 只保留关键指标
    compact_level: 摘要+按需加载详情
    key_fields_only: 决策必需字段

  limits:
    max_context_tokens: 8000
    max_cases: 5
    max_rules: 10
    max_suggestions: 10
```

**决策记录**:

```yaml
DECISION_RECORD:
  structure:
    - decision_id, timestamp
    - context_snapshot
    - input: suggestion, related
    - reasoning: factors, alternatives, chosen
    - output: tasks, priority, dependencies
    - confidence: 0-100

  usage:
    - 审计追溯
    - 效果评估
    - 学习优化
```

---

## 模块F：部署控制

### F.1 命令白名单细化

**命令分类与限制**:

```yaml
COMMAND_WHITELIST:
  service_management:
    - command: "systemctl"
      allowed_actions: [start, stop, restart, status]
      allowed_services: [nginx, postgresql, redis, app-*]
      
  process_management:
    - command: "ps"
      allowed_params: [aux, -ef, --pid]
    - command: "kill"
      allowed_signals: [TERM, HUP]
      forbidden_signals: [KILL]
      require_confirmation: true
      
  file_operations:
    - command: "ls"
      forbidden_paths: [/root, /etc/shadow, *.key]
    - command: "cat"
      forbidden_patterns: [*password*, *secret*]
    - command: "rm"
      allowed_paths: [/tmp/*, /var/log/app/*.old]
      require_confirmation: true
      
  deployment:
    - command: "git"
      allowed_actions: [pull, checkout, status]
      forbidden: [push, "reset --hard"]
    - command: "docker"
      allowed_actions: [build, up, down, ps]
      forbidden: ["system prune"]
```

**执行前检查**:

```yaml
COMMAND_EXECUTION_CHECK:
  pre_check:
    - 命令是否在白名单
    - 参数是否允许
    - 路径是否允许
    - 是否需要确认
    
  approval_flow:
    no_approval: 查询类、状态检查
    auto_approval: 低风险操作
    require_confirmation: kill、rm、restart
    require_human: 删库、改系统配置、操作密钥
```

---

### F.2 灰度发布策略

**发布策略类型**:

```yaml
GRAY_RELEASE_MODEL:
  canary:  # 金丝雀
    stages: [5%, 20%, 50%, 100%]
    thresholds:
      error_rate: "< 1%"
      response_time: "P99 < 1s"
      
  blue_green:  # 蓝绿
    process: [部署Green → 验证 → 切换 → 保留Blue]
    
  rolling:  # 滚动
    process: [逐台更新 → 验证 → 继续]
```

**自动回滚触发**:

```yaml
ROLLBACK_TRIGGERS:
  - error_rate > 5%
  - P99响应时间 > 3秒
  - 服务崩溃
  - 业务指标下跌 > 20%
```

**流量控制**:

```yaml
TRAFFIC_CONTROL:
  load_balancer: 权重配置
  user_based: 用户ID取模
  header_based: HTTP Header判断
```

---

### F.3 部署窗口管理

**部署窗口定义**:

```yaml
DEPLOYMENT_WINDOW:
  normal:
    schedule: "工作日 09:00-18:00"
    auto_approve: true
    
  restricted:
    schedule: "工作日 18:00-22:00"
    require_reason: true
    
  frozen:
    schedule: "每日 22:00-09:00, 周末"
    allow_emergency: true
    require_human_approval: true
    
  special:
    schedule: "特定日期（如大促）"
    allow_emergency: false
```

**部署类型规则**:

| 类型 | 允许窗口 | 审批 |
|------|----------|------|
| emergency | 全部 | AI自主 |
| hotfix | normal, restricted | AI自主 |
| normal | normal | AI自主 |
| feature | normal | 建议人类确认 |
| major | normal | 必须人类确认 |

**禁止日历**:

```yaml
BLACKOUT_DAYS:
  - name: "双11"
    dates: ["11-01", "11-11", "11-12"]
  - name: "春节"
    dates: ["春节前7天", "春节后3天"]
```

---

### F.4 多服务器协调

**服务器拓扑策略**:

| 拓扑 | 策略 |
|------|------|
| single | 直接部署 |
| cluster | 滚动更新 |
| tiered | 按层顺序 |
| microservice | 按依赖关系 |

**滚动更新流程**:

```yaml
ROLLING_UPDATE:
  config:
    batch_size: 1
    min_available: 50%
    
  process:
    1. 选择一台服务器
    2. 从LB移除
    3. 执行部署
    4. 健康检查
    5. 加回LB
    6. 验证
    7. 重复
```

**分层部署顺序**:

```yaml
TIERED_ORDER:
  1. database (先备后主)
  2. cache (逐节点)
  3. application (滚动)
  4. web (滚动)
```

**并行控制**:

```yaml
PARALLEL_DEPLOYMENT:
  max_parallel:
    global: 3
    per_service: 1
    
  allow_parallel:
    - 不同服务实例
    - 同服务不同节点（滚动时）
    
  forbid_parallel:
    - 同DB主从
    - 同服务所有节点
```

---

## 深入设计完成

- [x] 模块A：三角验证架构
- [x] 模块B：提示词约束框架
- [x] 模块C：经验沉淀机制
- [x] 模块D：自愈与守护者
- [x] 模块E：AI决策大脑
- [x] 模块F：部署控制

---

**文档版本**: v1.0
**最后更新**: 2026-04-02
**状态**: 深入设计完成