/**
 * Static metadata about each platform and source — from data sources audit.
 * Displayed on the admin page to help understand each source's real situation.
 */

export interface SourceNote {
  signalRate?: string;    // e.g. "17%" — ratio of useful posts
  coverage?: string;      // e.g. "~5 days" — time span of fetched data
  quality?: "high" | "medium" | "low";
  notes?: string;         // specific observations
}

export interface HowItWorksSection {
  title: string;
  items: string[];
}

export interface PlatformMeta {
  label: string;
  order: number;
  apiType: string;         // e.g. "REST API (public)", "GraphQL (token required)"
  rateLimit?: string;      // e.g. "600 calls/day"
  authRequired: boolean;
  language: "en" | "zh" | "mixed";
  pros: string[];
  cons: string[];
  howItWorks?: HowItWorksSection[];  // detailed mechanism explanation
  sourceNotes?: Record<string, SourceNote>;  // keyed by identifier
}

export const PLATFORM_META: Record<string, PlatformMeta> = {
  hn: {
    label: "Hacker News",
    order: 1,
    apiType: "Firebase API + Algolia Search API",
    rateLimit: "Firebase: 无硬性限制；Algolia: 10k req/hr (public)",
    authRequired: false,
    language: "en",
    pros: [
      "技术社区标杆，帖子质量高",
      "Ask HN / Show HN 有明确的需求和展示信号",
      "Firebase + Algolia 双模式：覆盖列表 + 关键词搜索",
      "Algolia 按关键词搜索痛点/工具需求帖，大幅提升覆盖率",
    ],
    cons: [
      "topstories 以新闻为主，痛点信号几乎为零（已降为 tier 2）",
      "需要逐条 fetch item 详情，采集慢（~10s）",
      "Algolia 不支持 OR 语法，需多次查询合并去重",
    ],
    howItWorks: [
      {
        title: "双 API 架构",
        items: [
          "HN 采集使用两套独立 API：Firebase Realtime Database（官方）和 Algolia Search API（第三方全文搜索）",
          "Firebase API：按列表端点拉取（topstories/askstories/showstories），返回 story ID 列表，需逐条 fetch 详情",
          "Algolia API：按关键词全文搜索 HN 帖子（search_by_date 端点），支持按 points 和时间过滤，单次返回完整帖子信息",
          "两套 API 由同一个 HNCollector 实例处理，通过 source identifier 前缀路由：search: 开头走 Algolia，否则走 Firebase",
          "Algolia 不返回评论内容，因此搜到帖子后仍需用 Firebase API 拉评论",
          "Firebase 无硬性频率限制；Algolia 公开 API 10,000 次/小时，日跑 1-2 次无压力",
        ],
      },
      {
        title: "Firebase 采集流程（askstories / showstories / topstories）",
        items: [
          "1. 调用 /{endpoint}.json 获取 story ID 列表 — 取前 hot_limit 条（Ask=80, Show=30, Top=30）",
          "2. 并发 fetch 每条 story 详情（信号量限 10 并发），获取标题、正文、分数、时间等",
          "3. 质量过滤 — 低于 min_score 的帖子跳过（Ask≥3, Show≥5, Top≥50）",
          "4. 时效过滤 — 超过 max_age_hours 的帖子跳过（Ask/Show=48h, Top=24h）",
          "5. Negative 关键词过滤 — 命中招聘/求职类关键词的帖子被丢弃",
          "6. 跨源去重 — 检查 _seen_ids 集合，已被其他 HN 源采集过的帖子跳过",
          "7. 拉评论 — 只对通过所有过滤的帖子调用 Firebase 获取 top N 条评论（减少无效 HTTP 请求）",
          "8. 构建 CollectedPost — source='hn', community=端点名, language='en'",
        ],
      },
      {
        title: "Algolia 采集流程（search:pain_points / search:tool_requests / search:willingness_to_pay）",
        items: [
          "1. 读取 source 配置中的 search_queries 关键词列表（每个 source 6 个左右关键词）",
          "2. 逐个关键词调用 Algolia search_by_date 接口 — Algolia 不支持 OR 语法，必须逐个查",
          "3. 每次查询带 numericFilters 过滤：points≥N 且 created_at_i≥截止时间戳",
          "4. 结果按 objectID 去重合并（多个关键词可能命中同一帖子）",
          "5. 总结果数上限为 hot_limit（Pain Points=50, Tool Requests=30, Pay Signals=20）",
          "6. 跨源去重 — 检查 _seen_ids，已被 Firebase 源采集过的帖子跳过",
          "7. 对每条帖子用 Firebase API 重新 fetch 以获取 kids 列表，然后拉评论",
          "8. 构建 CollectedPost — community=identifier（如 search:pain_points）",
        ],
      },
      {
        title: "Algolia 关键词选择（经过实测验证）",
        items: [
          "关键词经过逐个对 Algolia API 实测，筛选标准：24h 内有 ≥3 条命中 + 标题与痛点/工具需求相关",
          "pain_points：pain point / tired of / hate using / why is there no / impossible to / better way to",
          "tool_requests：looking for a tool / alternative to / need a tool / best tool for / open source alternative / anyone built",
          "willingness_to_pay：would pay for / willing to pay / business idea",
          "淘汰的关键词示例：frustrated（命中太广泛）、hate（返回新闻/政治）、broken/terrible（科技新闻噪音）",
          "关键词需要定期复查 — 命中量会随时间变化，可用 scripts/test_hn_keywords.py 脚本验证",
        ],
      },
      {
        title: "跨源去重机制",
        items: [
          "HNCollector 实例维护一个 _seen_ids: set[int]，在单次 pipeline run 内所有 HN 源共享",
          "同一帖子可能同时出现在 askstories 列表和 Algolia 搜索结果中 — 去重避免重复分析",
          "Pipeline 按源配置顺序执行：先 Firebase（Ask → Show → Top），后 Algolia（Pain → Tool → Pay）",
          "Algolia 源会自动跳过已被 Firebase 源采集的帖子，反之亦然",
          "去重基于 HN story ID（整数），不是 source_id 前缀",
          "实测约 10-20 条帖子会被跨源去重拦截（占原始总量约 15-20%）",
        ],
      },
      {
        title: "实测数据（2026-03-05）",
        items: [
          "单次采集总量：约 78 篇去重后唯一帖子，跨源重复 0",
          "Firebase 源产出：Ask=20篇, Show=6篇, Top=18篇 — 共 44 篇（56%）",
          "Algolia 源产出：Pain Points=9篇, Tool Requests=10篇, Pay Signals=15篇 — 共 34 篇（44%）",
          "采集耗时：每个源约 7-17 秒（主要花在逐条 fetch story 详情 + 拉评论），总计约 70-80 秒",
          "预估信噪比：约 60-70% 有效帖子，剩余噪音交给 Stage 1 LLM 过滤",
          "Top Stories 信噪比最差（科技新闻为主），已降为 Tier 2",
        ],
      },
      {
        title: "注意事项",
        items: [
          "Firebase API 逐条 fetch 是性能瓶颈 — 每个 Firebase 源约 30-80 次 HTTP 请求，建议不要大幅增加 hot_limit",
          "Algolia 额外对每条帖子做一次 Firebase fetch（获取评论），增加了请求量和延迟",
          "Algolia 挂掉不影响 Firebase 核心采集 — 异常会被 catch 返回空列表，优雅降级",
          "Algolia search_by_date 按时间排序（非相关性），可能遗漏相关性高但较旧的帖子",
          "搜索关键词是「全文匹配」不是「语义搜索」 — hate using 和 hate 命中完全不同的内容",
          "_seen_ids 不跨 pipeline run 持久化 — 每次采集都是全新的去重集合，历史去重靠数据库 source_id 唯一约束",
          "新增关键词前必须用 scripts/test_hn_keywords.py 验证效果，避免引入噪音（如 hate 会匹配政治新闻）",
        ],
      },
    ],
    sourceNotes: {
      topstories: { signalRate: "~0%", quality: "low", notes: "科技新闻为主，min_score=50 过滤低分帖，已降为 Tier 2" },
      askstories: { signalRate: "~17%", quality: "high", coverage: "~2天", notes: "最佳 Firebase 来源，min_score=3 + 48h 时间窗口" },
      showstories: { signalRate: "~12%", quality: "medium", coverage: "~2天", notes: "产品展示/竞品情报，min_score=5 + 48h 时间窗口" },
      "search:pain_points": { signalRate: "~40%", quality: "high", coverage: "24h", notes: "Algolia 搜 pain point/tired of/hate using/why is there no/impossible to/better way to" },
      "search:tool_requests": { signalRate: "~35%", quality: "high", coverage: "24h", notes: "Algolia 搜 looking for a tool/alternative to/need a tool/best tool for/open source alternative/anyone built" },
      "search:willingness_to_pay": { signalRate: "~25%", quality: "medium", coverage: "48h", notes: "Algolia 搜 would pay for/willing to pay/business idea" },
    },
  },

  v2ex: {
    label: "V2EX",
    order: 2,
    apiType: "REST API v1(public) / v2(token)",
    rateLimit: "v2 API: 600 calls/hr，每次采集约 200-300 calls，日跑 1 次无压力",
    authRequired: false,
    language: "zh",
    pros: [
      "中文开发者社区活跃度高，日均约 80 帖进入 LLM 分析",
      "create/programmer/qna 三个核心节点痛点密度 10-18%",
      "v2 API 支持分页 + 回复获取，有 token 时体验完整",
      "多层过滤链：72h 时效 → 空内容跳过 → 28 个 negative 关键词拦截",
      "按回复数排序，高讨论度帖子优先进入 LLM",
    ],
    cons: [
      "v2 API 600/hr 配额，连续跑测试会触发 IP 级限流（约 10 分钟恢复）",
      "qna 节点生活类噪声仍存在（剪鼻毛、人体工学椅等），交由 Stage 1 LLM 过滤",
      "无 token 时只能用 v1 API（每节点约 20 帖，无分页无回复）",
      "V2EX 无 upvote 机制，用回复数替代 score，信号弱于 Reddit/HN",
      "cloud/macos 等小众节点 72h 内帖量少（1-6 帖），但不浪费额外 API 配额",
    ],
    howItWorks: [
      {
        title: "API 机制",
        items: [
          "V2EX 提供两套 API：v1（公开免认证）和 v2（需 Personal Access Token）",
          "v1 API 端点：topics/hot.json、topics/latest.json、topics/show.json?node_name=xxx，每次返回约 20 条，不支持分页",
          "v2 API 端点：/nodes/{name}/topics?p=页码、/topics/{id}/replies?p=页码，每页 20 条，支持分页",
          "有 token 时自动走 v2（分页 + 回复获取），无 token 时降级到 v1（单页 + 无回复）",
          "Token 在 v2ex.com/settings#tokens 创建，有效期 30/60/90/180 天，需定期更换",
          "频率限制：600 次/小时/IP，限流后返回 403，通常约 10 分钟恢复",
        ],
      },
      {
        title: "采集流程（每个 source 独立执行）",
        items: [
          "1. 调用 API 获取帖子列表 — Tier1 节点拉 100 条（约 5 页），Tier2 拉 50 条（约 3 页），页间间隔 0.2s",
          "2. 数据标准化 — 统一 v1/v2 API 返回的字段差异（node 嵌套结构、content vs content_rendered 等）",
          "3. 时效性过滤 — 丢弃 created 时间戳超过 72 小时的帖子（可通过 source_config.max_age_hours 配置）",
          "4. 空内容过滤 — 跳过无正文且回复数 < 2 的帖子（标题+0 回复信息密度太低，浪费 LLM 调用）",
          "5. Negative 关键词过滤 — 检查标题+正文，命中 28 个屏蔽词（招聘/游戏/VPN/二手交易等）的帖子被丢弃",
          "6. 按回复数降序排序 — 高讨论度帖子排在前面，确保质量优先",
          "7. 获取回复内容 — 有 token 且回复数 ≥ 3 的帖子，并发获取前 10 条回复（信号量限 5 并发，间隔 0.2s）",
          "8. 构建 CollectedPost — 回复数填入 score 字段（V2EX 无 upvote），language 固定 'zh'",
        ],
      },
      {
        title: "过滤效果（实测数据）",
        items: [
          "以 9 个 source 共 550 条原始帖子为例：",
          "时效性过滤淘汰约 185 条（34%）— 主要是 node 端点翻页拉到的旧帖",
          "空内容过滤淘汰约 2 条（<1%）— V2EX 帖子大部分有正文",
          "Negative 关键词过滤淘汰约 6 条（1%）— 招聘/求职/游戏相关",
          "最终约 247 条（45%）进入下游 Stage 1 LLM 分析",
          "其中约 32 条（13%）含 positive 痛点信号（关键词匹配），其余依赖 LLM 语义判断",
        ],
      },
      {
        title: "注意事项",
        items: [
          "Token 过期后不会报错，会静默降级到 v1 API（帖子数量骤降），需定期检查",
          "连续多次运行采集会快速消耗 600/hr 配额（每次约 200-300 次调用），触发 IP 级 403 限流",
          "V2EX 节点名是英文标识（如 create、programmer），并非中文名，新增节点前需通过 /api/nodes/all.json 确认",
          "部分节点活跃度极低（cloud 72h 仅 1 帖），但不浪费额外 API 配额（一页就结束），留着无害",
          "qna 节点的生活类噪声（旅游、电器、健康等）很难通过关键词穷举过滤，依赖 Stage 1 LLM 做语义判断是合理的分工",
          "score 字段存储的是回复数（不是投票数），与 Reddit/HN 的 score 含义不同，下游分析需注意",
        ],
      },
    ],
    sourceNotes: {
      create: { signalRate: "~18%", quality: "medium", coverage: "72h", notes: "Tier1 核心节点 — 产品创意/工具讨论，100 帖/次" },
      programmer: { signalRate: "~14%", quality: "medium", coverage: "72h", notes: "Tier1 核心节点 — 技术痛点，平均回复数 16.5，互动最高" },
      qna: { signalRate: "~10%", quality: "medium", coverage: "72h", notes: "Tier1 核心节点 — 求助帖量最大（82 帖/次），含生活噪声" },
      share: { signalRate: "~4%", quality: "low", coverage: "72h", notes: "Tier2 — 工具分享/发现，信号间接但有参考价值" },
      macos: { signalRate: "~33%", quality: "high", coverage: "72h", notes: "Tier2 — 帖量少但痛点密度高，软件吐槽多" },
      cloud: { signalRate: "N/A", quality: "low", coverage: "72h", notes: "Tier2 — 活跃度低，72h 仅约 1 帖" },
      starter: { signalRate: "待验证", quality: "medium", coverage: "72h", notes: "Tier2 — 创造者节点，344 帖总量" },
      business: { signalRate: "待验证", quality: "medium", coverage: "72h", notes: "Tier2 — 商业模式讨论，438 帖总量" },
      meet: { signalRate: "待验证", quality: "medium", coverage: "72h", notes: "Tier2 — 创业组队，590 帖总量" },
    },
  },

  reddit: {
    label: "Reddit",
    order: 3,
    apiType: "Public JSON Endpoints（无需 API key）",
    rateLimit: "~10 req/min（无认证公开端点），listing 间隔 6.5s，评论间隔 1s",
    authRequired: false,
    language: "en",
    pros: [
      "全球最大开发者讨论社区，21 个 subreddit 覆盖 SaaS/创业/独立开发/DevOps 等",
      "单次采集约 450 篇唯一帖子 — 所有数据源中数据量最大",
      "评论质量高，每篇通过过滤的帖子自动拉取 Top 10 评论",
      "无需任何 API key — 使用 reddit.com 公开 JSON 端点，零配置即可运行",
      "双列表策略（hot + new）覆盖热门帖和新鲜帖，不遗漏任何时段",
    ],
    cons: [
      "公开端点频率限制严格（~10 req/min），每个 subreddit 需 6.5s 间隔",
      "单次全量采集 21 个 subreddit 耗时约 15-20 分钟（含评论拉取）",
      "Reddit 2025 年 11 月关闭自助 API key 申请，公开端点是目前唯一免费途径",
      "无认证端点偶尔返回 429/503，需依赖重试和优雅降级",
      "公开端点每次最多返回 100 条帖子（API 硬限制）",
    ],
    howItWorks: [
      {
        title: "API 机制",
        items: [
          "使用 Reddit 公开 JSON 端点 — 在任意页面 URL 后加 .json 即可获取结构化数据",
          "列表端点：https://www.reddit.com/r/{subreddit}/hot.json 和 /new.json",
          "评论端点：https://www.reddit.com/r/{subreddit}/comments/{post_id}.json",
          "无需任何认证 — 只需设置 User-Agent 头（OpportunityRadar/0.1）",
          "Reddit 2025 年 11 月起不再提供自助 API key 申请（需通过 Responsible Builder Policy 审批），公开 JSON 端点是目前最可靠的免费方案",
          "每次请求最多返回 100 条帖子（API 硬限制），通过 limit 参数控制",
        ],
      },
      {
        title: "采集流程（每个 subreddit 独立执行）",
        items: [
          "1. 拉取 hot 列表 — 获取该 subreddit 的热门帖子（Tier1: 100条, Tier2: 50条）",
          "2. 等待 6.5 秒 — 遵守公开端点 ~10 req/min 的频率限制",
          "3. 拉取 new 列表 — 获取最新帖子（与 hot 同样数量），确保不遗漏新鲜内容",
          "4. 合并去重 — 按帖子 fullname（如 t3_abc123）去重，hot 和 new 可能有重叠",
          "5. 质量过滤链 — 依次执行：置顶跳过 → 时效过滤（48h）→ 分数过滤（Tier1≥2, Tier2≥3）→ Negative 关键词过滤",
          "6. 拉取评论 — 对每篇通过过滤的帖子，调用评论端点获取 Top 10 条评论（间隔 1s）",
          "7. 评论清洗 — 跳过 [deleted] 和 AutoModerator 的评论，只保留真实用户回复",
          "8. 构建 CollectedPost — source='reddit', community=subreddit名, language='en'",
        ],
      },
      {
        title: "频率限制策略",
        items: [
          "Reddit 公开端点无官方文档说明限制，实测约 10 req/min 安全",
          "列表请求间隔 6.5 秒（LISTING_DELAY）— 每个 subreddit 的 hot 和 new 之间",
          "评论请求间隔 1.0 秒（COMMENT_DELAY）— 评论端点压力较小，可以更频繁",
          "每个 subreddit 总耗时 ≈ 6.5s + (通过过滤的帖子数 × 1s) ≈ 30-60 秒",
          "21 个 subreddit 全量采集总耗时约 15-20 分钟",
          "触发 429 时当前 subreddit 返回空列表（优雅降级），不影响其他 subreddit 采集",
        ],
      },
      {
        title: "过滤链详解",
        items: [
          "置顶帖过滤 — stickied=true 的帖子直接跳过（通常是版规/公告，无痛点信号）",
          "时效性过滤 — created_utc 超过 max_age_hours（默认 48 小时）的帖子丢弃",
          "分数过滤 — score（upvotes - downvotes）低于 min_score 的帖子丢弃（Tier1≥2, Tier2≥3）",
          "Negative 关键词过滤 — 标题+正文命中 hiring/job posting/salary 等关键词的帖子丢弃",
          "注意：不做 positive 关键词前置过滤 — Reddit 帖子表达多样，痛点信号需要 LLM 语义理解",
          "实测过滤率：约 60-70% 的帖子通过过滤进入 LLM 分析阶段",
        ],
      },
      {
        title: "注意事项",
        items: [
          "公开 JSON 端点是非官方用法 — Reddit 可能随时调整，但目前是社区广泛使用的方案",
          "User-Agent 必须设置 — 不设置会被直接拒绝（返回 403）",
          "帖子的 score 是 upvotes - downvotes，与 HN 的 points 类似但量级不同",
          "selftext 字段可能为空（link-type posts）— 此时标题是唯一的文本信号",
          "评论拉取是性能瓶颈 — 每篇帖子一次 HTTP 请求，20 篇通过过滤就需要 20 秒",
          "metadata_extra 中保存 upvote_ratio（如 0.95 = 95% 赞成）和 is_self（是否为自文本帖），可用于下游分析加权",
          "Pipeline 中所有 subreddit 的采集是并发执行的（asyncio.gather），但每个 subreddit 内部是串行的",
        ],
      },
    ],
    sourceNotes: {
      // Tier 1 — hot_limit=100, new_limit=100, min_score=2
      SaaS: { signalRate: "~25%", quality: "high", coverage: "48h", notes: "Tier1 — SaaS 讨论核心社区，痛点/需求帖密度高" },
      selfhosted: { signalRate: "~20%", quality: "high", coverage: "48h", notes: "Tier1 — 自托管软件需求，用户经常寻找替代方案" },
      macapps: { signalRate: "~15%", quality: "medium", coverage: "48h", notes: "Tier1 — Mac 应用推荐/吐槽，工具类需求多" },
      androidapps: { signalRate: "~12%", quality: "medium", coverage: "48h", notes: "Tier1 — Android 应用推荐/吐槽" },
      startups: { signalRate: "~20%", quality: "high", coverage: "48h", notes: "Tier1 — 创业讨论，idea 验证和痛点分享" },
      Entrepreneur: { signalRate: "~15%", quality: "medium", coverage: "48h", notes: "Tier1 — 创业者社区，商业模式讨论" },
      smallbusiness: { signalRate: "~10%", quality: "medium", coverage: "48h", notes: "Tier1 — 小型企业主，工具/效率需求" },
      nocode: { signalRate: "~18%", quality: "high", coverage: "48h", notes: "Tier1 — 无代码工具讨论和需求" },
      webdev: { signalRate: "~10%", quality: "medium", coverage: "48h", notes: "Tier1 — Web 开发，工具/框架讨论" },
      devops: { signalRate: "~12%", quality: "medium", coverage: "48h", notes: "Tier1 — DevOps 工具和基础设施痛点" },
      sideproject: { signalRate: "~30%", quality: "high", coverage: "48h", notes: "Tier1 — 副项目展示/讨论，直接的产品创意信号" },
      indiehackers: { signalRate: "~25%", quality: "high", coverage: "48h", notes: "Tier1 — 独立开发者社区，产品验证和需求讨论" },
      // Tier 2 — hot_limit=50, new_limit=50, min_score=3
      ProductManagement: { signalRate: "~10%", quality: "medium", coverage: "48h", notes: "Tier2 — 产品管理，需求分析和工具讨论" },
      freelance: { signalRate: "~8%", quality: "medium", coverage: "48h", notes: "Tier2 — 自由职业者，效率工具需求" },
      artificial: { signalRate: "~12%", quality: "medium", coverage: "48h", notes: "Tier2 — AI 讨论和工具需求" },
      automation: { signalRate: "~15%", quality: "medium", coverage: "48h", notes: "Tier2 — 自动化工具需求，直接的建设信号" },
      opensource: { signalRate: "~10%", quality: "medium", coverage: "48h", notes: "Tier2 — 开源项目讨论和替代方案" },
      software: { signalRate: "~8%", quality: "low", coverage: "48h", notes: "Tier2 — 通用软件讨论，信号较分散" },
      AppIdeas: { signalRate: "~35%", quality: "high", coverage: "48h", notes: "Tier2 — 应用创意，痛点密度最高的社区之一" },
      microsaas: { signalRate: "~30%", quality: "high", coverage: "48h", notes: "Tier2 — Micro SaaS 讨论，与产品高度相关" },
      buildinpublic: { signalRate: "~20%", quality: "medium", coverage: "48h", notes: "Tier2 — 公开构建，产品开发过程分享" },
    },
  },

  github: {
    label: "GitHub",
    order: 4,
    apiType: "REST API v3 + GraphQL API + Search API",
    rateLimit: "REST 5000/hr + GraphQL 5000 points/hr (with token), Search API 30 req/min",
    authRequired: false,
    language: "en",
    pros: [
      "4 种数据源 × 8 种信号类型 = 69 个独立查询，覆盖面极广",
      "Issue 的 reactions（👍/👀）是天然的需求验证信号 — 有人点赞说明痛点真实",
      "Discussions 提供论坛式深度讨论（feature request、RFC、Q&A），补充 Issue 覆盖不到的需求",
      "定点监控 12 个高星仓库（VSCode/React/Ollama 等）的 feature-request，精准捕获头部项目的功能缺口",
      "Trending repos 发现近 30 天新兴高星项目，提供竞品/市场趋势信号",
      "评论中的 workaround（'I ended up writing my own...'）和 me-too（'+1', 'same here'）是高质量市场空白指标",
      "API 限流自动重试（403/429），支持 Retry-After header 和指数退避",
    ],
    cons: [
      "Search API 限 30 次/分钟，69 个查询需要分批执行（自动 2s 间隔）",
      "无 token 时仅 60 req/hr，基本不可用 — 必须配置 GITHUB_TOKEN",
      "全局搜索偏向热门大仓库，小众项目信号较弱",
      "Discussion GraphQL 搜索返回结果较少（每查询约 1-3 条有效结果），但质量高",
      "跨查询重复较多（约 15-20%）— 已在 pipeline 层按 source_id 去重",
    ],
    howItWorks: [
      {
        title: "4 种数据源",
        items: [
          "① Issues 全局搜索（REST Search API）— 核心数据源，覆盖全平台所有公开 issue",
          "② Discussions 搜索（GraphQL API）— GitHub 项目内论坛，类似 Reddit 子版块，适合 feature request 和 RFC 讨论",
          "③ Repo Issues 定点监控（REST API）— 固定监控 12 个高星项目的 feature-request/enhancement 标签",
          "④ Trending Repos（REST Search API）— 搜索近 30 天新建且高星的仓库，发现新兴项目和竞品",
        ],
      },
      {
        title: "8 种信号类型",
        items: [
          "demand_gap（15 查询）— '想要但不存在'：someone should build / wish there was / would pay for / looking for a tool 等短语",
          "alternative（6 查询）— '现有工具不满意'：alternative to / frustrated with / too expensive / deal breaker",
          "workaround（4 查询）— '在用临时方案'：as a workaround / monkey patch / had to write my own / manual process",
          "abandoned（3 查询）— '工具已死需替代'：is deprecated / project is dead / looking for replacement",
          "integration（2 查询）— '缺少集成/自动化'：no integration / repetitive task（需 reactions>3-5）",
          "feature_gap（8 查询）— '高票功能请求'：label:feature-request/enhancement/proposal（需 reactions>5-10）",
          "unresolved_pain（3 查询）— '长期未解决的痛点'：reactions>20 + no:assignee / comments>30 + no:assignee",
          "trending（2 查询）— '近期需求爆发'：最近 30 天 reactions>5 的新 issue",
        ],
      },
      {
        title: "Issues 搜索机制（REST）",
        items: [
          "使用 GitHub Search API（GET /search/issues），按 reactions 降序排列",
          "自动注入 180 天时间窗口（created:>{180天前}），除非查询已含 created: 限定符",
          "max_age_days 配置项可覆盖默认时间窗口（trending 类型用 30 天）",
          "分页获取，每页最多 100 条，搜索间隔 2s（Search API 限 30 req/min）",
          "fetch_comments 默认开启 — 每个 issue 拉最多 5 条评论",
          "评论分析：检测 me-too 标记（'+1'、'same here'、'still needed' 等 14 个短语）计入评分",
        ],
      },
      {
        title: "Discussions 搜索机制（GraphQL）",
        items: [
          "使用 GitHub GraphQL API（search type: DISCUSSION），单次请求最多 100 条",
          "同时获取 upvoteCount（Discussion 原生投票）和 reactionGroups（emoji 反应）",
          "engagement = upvoteCount + 所有正面反应（THUMBS_UP + HEART + ROCKET + HOORAY + LAUGH）",
          "min_reactions 阈值为 2 — 至少有 2 个人表达了兴趣才保留",
          "min_repo_stars 阈值为 100 — 过滤掉冷门小仓库的低质量讨论",
          "不设时间窗口 — Discussion 搜索结果天然偏向近期活跃内容",
        ],
      },
      {
        title: "Repo 定点监控机制（REST）",
        items: [
          "预配置 12 个热门项目：next.js / react / svelte / fastapi / golang/go / docker/compose / kubernetes / vscode / neovim / langchain / ollama / supabase",
          "使用 GET /repos/{owner}/{repo}/issues 端点，按 reactions 降序",
          "通过 labels 参数筛选 feature-request / enhancement / feature 等标签",
          "同时获取仓库元信息（stargazerCount），附加到每条结果的 metadata_extra",
          "每个仓库限 30 条，总计约 150 条高质量功能需求",
        ],
      },
      {
        title: "Trending Repos 机制（REST）",
        items: [
          "使用 GET /search/repositories 端点，按 stars 降序排列",
          "5 个查询维度：近 30 天 stars>100 / 近 7 天 stars>50 / topic:alternative / topic:replacement / 'dev tool' stars>30",
          "max_age_days 自动注入 created:> 限定符，确保只捕获新项目",
          "结果 score = 仓库 stargazers_count，直接反映社区关注度",
          "metadata_extra 包含 forks、language、topics 等信息，供下游分析使用",
        ],
      },
      {
        title: "评分机制",
        items: [
          "Issues: score = (reactions_+1 + me_too_count + eyes/2) × age_multiplier + abandoned_bonus",
          "age_multiplier = 1.0 + min(days_open/365, 2.0) — 存在越久的问题说明越难解决",
          "abandoned_bonus = 20 — 无 assignee 的 issue 额外 +20 分（无人认领 = 更可能是真空地带）",
          "Discussions: score 同公式但不加 abandoned_bonus（Discussion 没有 assignee 概念）",
          "Discussions 的 engagement = upvotes + 所有正面 emoji 反应",
          "Trending repos: score = stargazers_count（直接用星数）",
        ],
      },
      {
        title: "过滤链（5 层）",
        items: [
          "1. API 查询层 — reactions:>N 内置于查询字符串，GitHub 在服务端过滤",
          "2. min_reactions 层 — collector 端二次检查 +1 反应数（demand_gap=0, alternative=2, feature_gap=5, unresolved=10）",
          "3. KeywordFilter 负面词 — 通用 7 个（hiring/job 等）+ GitHub 专用 13 个（voting issue/changelog/license 等）",
          "4. Pipeline 去重层 — 跨查询按 source_id 去重，消除同一 issue 被多个查询命中的冗余",
          "5. Stage 1 LLM 语义过滤 — 最终判断是否为有价值的产品机会信号",
        ],
      },
      {
        title: "API 限流与容错",
        items: [
          "所有 6 个 API 调用点支持自动重试：遇到 403/429 时最多重试 3 次",
          "优先使用 GitHub 返回的 Retry-After header，否则按 2s → 5s → 10s 指数退避",
          "Search API 请求间有 2s sleep，确保不超过 30 req/min 限制",
          "REST 并发信号量 10，Search 并发信号量 3 — 防止突发大量请求",
          "GraphQL 和 Trending 搜索失败时返回空列表，不阻塞其他数据源",
          "整体 API 预算：约 415 次调用/次采集，占 token 额度 ~8%（5000/hr 上限）",
        ],
      },
      {
        title: "实测数据（2026-03-05）",
        items: [
          "16 个代表性查询（覆盖所有 4 种数据源 + 8 种信号类型）产出 240 条结果",
          "全量 69 查询预估 800-1000 条（去重后），相比旧版 3 查询 ~110 条提升约 8 倍",
          "Issue 类查询平均每查询 19-20 条，质量最高（score 50-11000），含大量真实功能缺口",
          "Repo 监控每仓库约 10 条，VSCode 最高 score=11255（改字体需求 10 年未解决）",
          "Discussion 过滤后每查询 1-3 条（min_reactions=2 + min_repo_stars=100），全部来自高星仓库",
          "Trending Repos 每查询 10 条，stars 500-22000，成功捕获近 30 天爆发增长项目",
          "跨查询重复率约 15-20%（pipeline 层自动去重），不影响最终入库数量",
        ],
      },
      {
        title: "注意事项",
        items: [
          "必须配置 GITHUB_TOKEN 环境变量 — 无 token 时 REST 仅 60 req/hr，Search API 仅 10 req/min，基本不可用",
          "69 个查询全量执行需约 5-8 分钟（主要受 Search API 30 req/min 限制 + 评论拉取）",
          "demand_gap 类查询的 min_reactions=0 是设计如此 — 短语本身已高精度，零反应的也可能是早期需求",
          "feature_gap 用 label: 搜索，依赖项目维护者正确打标签 — 没有 label 的功能请求会漏掉",
          "Discussions 的 GraphQL 搜索不支持 sort:reactions，结果按相关性排列，可能遗漏高票但关键词不匹配的讨论",
          "Trending repos 的 created:> 限定符只看仓库创建时间，不包括近期爆火的老仓库",
          "GitHub 专用负面词列表需要定期维护 — 新类型的噪音（如 AI 生成的 spam issue）可能需要新增过滤词",
          "可通过 scripts/test_github_live.py 实测查询效果，16 个代表性查询覆盖所有模式和信号类型",
        ],
      },
    ],
  },

  stackoverflow: {
    label: "Stack Overflow",
    order: 5,
    apiType: "REST API v2.3",
    rateLimit: "300/day (no key), 10000/day (with key)",
    authRequired: false,
    language: "en",
    pros: [
      "结构化数据丰富 — tags、view_count、bounty_amount、is_accepted 等字段可精准定位信号",
      "tool_search 12 个搜索词覆盖工具需求、替代方案、痛点吐槽等多种机会模式",
      "unresolved 模式精准找到「有人问但没人满意回答」的真实需求缺口",
      "答案批量获取作为 top_comments，提供 workaround 和验证信息",
      "bounty 问题有明确的付费意愿信号",
    ],
    cons: [
      "SO 本质是技术问答，不是讨论社区 — 绝大多数是编程 Q&A，需在采集端精准定位",
      "Bounty 全站活跃数通常仅 4-6 个，量极少（平台特征，非代码问题）",
      "无 API key 时日额度仅 300 次，top_comments 获取可能不完整",
      "tool_search 查询词多（12 个），每次采集约 25-30 次 API 调用",
    ],
    howItWorks: [
      {
        title: "API 机制",
        items: [
          "使用 Stack Exchange REST API v2.3（api.stackexchange.com），覆盖 SO 及所有 SE 站点",
          "三种采集模式通过 source identifier 区分：bounty、unresolved、tool_search",
          "API 请求带 filter=withbody 参数获取完整正文（默认不返回 body）",
          "支持可选 API key（STACKOVERFLOW_API_KEY 环境变量），有 key 10000 次/天，无 key 300 次/天",
          "信号量限 5 并发，请求间隔 0.1s，避免触发 rate limit",
          "分页逻辑通过 SE API 的 has_more 标志控制，最多翻 3 页",
        ],
      },
      {
        title: "Bounty 模式 — 赏金问题",
        items: [
          "调用 /questions/featured 端点 — 返回当前全站所有活跃赏金问题",
          "赏金问题是用户花积分（50-500）悬赏求解的问题，有明确的「花钱求解决」信号",
          "不设时间窗口 — 活跃赏金天然是新鲜的（赏金到期会自动消失）",
          "全站活跃赏金通常仅 4-6 个，数量极少但质量极高",
          "每个赏金问题的 bounty_amount 记入 metadata_extra，下游可按赏金金额加权",
        ],
      },
      {
        title: "Unresolved 模式 — 未解决的热门问题",
        items: [
          "调用 /questions/unanswered 端点 — 返回「无被接受答案且无高票答案」的问题",
          "注意：这不是「零答案」— 可能有人回答了但提问者不满意，说明问题确实未被解决",
          "默认 90 天时间窗口（fromdate 参数），避免拉到陈年老问题",
          "按投票数降序排列（sort=votes），优先获取关注度高的未解决问题",
          "典型采集量：约 60 条/次，涵盖各技术领域的真实痛点",
          "适合发现「很多人遇到但没有好方案」的市场空白",
        ],
      },
      {
        title: "Tool Search 模式 — 工具需求搜索",
        items: [
          "调用 /search/advanced 端点 — 使用 12 个搜索词逐个查询并去重合并",
          "搜索词覆盖多种机会模式：工具推荐（recommend a tool, is there a library, any tool for）、替代方案（alternative to, replacement for）、痛点表达（frustrated with, better way to, wish there was）、建设需求（someone should build, automate, is there a service, looking for a tool）",
          "默认 365 天时间窗口（fromdate 参数），覆盖近一年的需求",
          "按活跃度排序（sort=activity），近期有新活动的问题排在前面",
          "跨查询去重 — 同一问题被多个搜索词命中只保留一次",
          "每个查询最多翻 2 页，总上限 80 条/次",
          "典型采集量：约 50-60 条/次，约 50% 标题含明确的机会信号关键词",
        ],
      },
      {
        title: "答案获取（所有模式共享）",
        items: [
          "问题采集完成后，批量获取每个问题的 Top 3 答案",
          "使用 /questions/{ids}/answers 端点，每次最多传 100 个 ID（API 限制）",
          "答案按投票数降序排列，截取前 3 条作为 top_comments",
          "每条答案包含：author、body（截取前 500 字符）、score、is_accepted",
          "答案中的 workaround（\"I ended up writing my own...\"）是重要的市场空白信号",
          "无 API key 时 rate limit 可能导致部分问题的答案获取失败（返回空列表），不影响问题本身",
        ],
      },
      {
        title: "过滤链",
        items: [
          "1. 负分过滤 — score < 0 的问题直接丢弃（社区认为质量差的内容）",
          "2. Negative 关键词过滤 — 标题+正文命中 hiring/job posting/salary 等关键词的帖子被丢弃",
          "3. 时间窗口过滤 — 由 API 的 fromdate 参数在服务端完成，不拉多余数据",
          "注意：不做 positive 关键词前置过滤 — SO 的机会信号需要语义理解，交给 Stage 1 LLM 判断",
        ],
      },
      {
        title: "实测数据（2026-03-05）",
        items: [
          "单次采集总量：119 条去重后唯一帖子",
          "Bounty：4 条，9-16 天内，赏金 50-100",
          "Unresolved：59 条，1-90 天内（中位 30 天），平均 5.4 分 / 258 浏览",
          "Tool Search：56 条，0-348 天内（中位 4 天，31 条在 7 天内），平均 1.2 分 / 323 浏览",
          "跨模式重复：0 条",
          "有 top_comments 的问题：约 5-7 条（无 API key 时 rate limit 影响，配 key 后会大幅改善）",
        ],
      },
      {
        title: "注意事项",
        items: [
          "SO 与 Reddit/HN 本质不同 — 是结构化问答不是讨论社区，不能「广撒网靠 LLM 筛」，必须在采集端精准定位",
          "无 API key 时每天仅 300 次请求，建议配置 STACKOVERFLOW_API_KEY（stackapps.com 免费注册获取）",
          "tool_search 的 12 个搜索词会产生约 25-30 次 API 调用 — 无 key 时占日额度约 10%",
          "答案中的 is_accepted 字段是验证信号 — 被接受的答案说明有可用方案，未接受说明需求仍未满足",
          "tags 字段（存入 community 和 metadata_extra.tags）可用于下游按技术栈分类",
          "SE API 的 answers 参数含义是「最小答案数」不是「精确答案数」— 勿用 answers:0 试图过滤「无答案」",
        ],
      },
    ],
    sourceNotes: {
      bounty: { signalRate: "~80%", quality: "high", coverage: "活跃赏金", notes: "数量极少（4-6条），但质量极高 — 用户愿花积分求解" },
      unresolved: { signalRate: "~40%", quality: "medium", coverage: "90天", notes: "无被接受/高票答案的问题，59 条/次，真实需求缺口" },
      tool_search: { signalRate: "~50%", quality: "medium", coverage: "365天", notes: "12 个搜索词覆盖工具需求/替代方案/痛点，56 条/次" },
    },
  },

  devto: {
    label: "Dev.to",
    order: 6,
    apiType: "Forem REST API (public)",
    rateLimit: "3 GET/s（无认证），触发 429 后返回 Retry-After 头",
    authRequired: false,
    language: "en",
    pros: [
      "11 个 tag source 覆盖 discuss/help/showdev/startup/buildinpublic/saas/opensource/devtools/architecture/cli/performance",
      "互动门槛过滤（reactions≥1）消除 60% 零互动噪音，单次采集约 184 篇全部有互动",
      "文章正文获取 — 对通过互动门槛的帖子二次请求拿 body_markdown（平均 2584 字符），Stage 1 有充足信息判断",
      "API 免费无认证，零配置即可运行",
      "tag:help 是用户求助帖（痛点信号），tag:startup/buildinpublic/saas 直接对口创业/SaaS 讨论",
    ],
    cons: [
      "博客文章平台，不是讨论型社区 — 帖子质量参差，AI 推广帖仍占 ~30%（已交由 Stage 1 LLM 过滤）",
      "正文二次获取增加 API 调用 — 11 个 source 约 250-300 次请求，采集耗时约 90-120 秒",
      "列表 API 不返回文章正文 — 只有 description（~100 字符），必须逐篇 fetch /articles/{id} 获取全文",
      "3 req/s 限速 — 并发获取正文时 Semaphore(3) + 0.35s 间隔控制，不可大幅提高 hot_limit",
      "互动数据相比 Reddit/HN 偏低 — 大部分帖子 reactions 1-5，高互动帖少",
    ],
    howItWorks: [
      {
        title: "API 机制",
        items: [
          "使用 Forem REST API（Dev.to 基于 Forem 平台）— 基础端点 https://dev.to/api",
          "列表端点：GET /api/articles?tag=xxx&top=N — 返回最近 N 天内最热门的文章，不含正文（只有 description ~100 字符）",
          "单篇端点：GET /api/articles/{id} — 返回完整文章，含 body_markdown（完整正文）",
          "评论端点：GET /api/comments?a_id={id} — 返回文章的评论列表",
          "频率限制：无认证 3 GET/s，触发 429 后服务器返回 Retry-After 头（通常几秒后恢复）",
          "无需任何认证 — 所有读取端点公开访问",
        ],
      },
      {
        title: "Source 配置（11 个 tag source）",
        items: [
          "每个 source 对应一个 Dev.to tag，通过 identifier 区分：discuss_daily / showdev / tag:xxx",
          "IDENTIFIER_MAP 中定义了命名标识（discuss_daily → tag=discuss, top=1；showdev → tag=showdev, top=1）",
          "tag: 前缀标识直接映射到 API 的 tag 参数，默认 top=1（取最近 1 天），可通过 source_config.top 覆盖",
          "低产量 tag（saas/cli/devtools/performance）配置 top=3（取 3 天内热门），确保有足够数据",
          "每个 source 配置 min_reactions=1（互动门槛），hot_limit 控制最大拉取数（30-60 篇）",
        ],
      },
      {
        title: "采集流程（四阶段）",
        items: [
          "1. 拉取文章列表 — 调用 /api/articles?tag=xxx&top=N&per_page=100，最多翻 3 页，累计到 hot_limit 上限",
          "2. 互动门槛过滤 — positive_reactions_count ≥ min_reactions（默认 1）即通过；如配置了 min_comments，则 OR 逻辑（满足任一即可）",
          "3. 并发获取正文 — 对通过互动门槛的帖子，asyncio.gather 并发调用 /api/articles/{id}，Semaphore(3) 限并发 + 每次 0.35s 间隔，正文截取前 3000 字符",
          "4. 关键词过滤 + 构建结果 — 在完整正文上运行 Negative 关键词过滤（hiring/job posting 等），通过后构建 CollectedPost",
          "• 评论获取：comments_count ≥ 5 的帖子额外拉取评论列表（同样受 Semaphore 控制）",
          "• 正文获取失败时 fallback 到 description（约 100 字符），不丢弃帖子",
        ],
      },
      {
        title: "互动门槛设计（关键优化）",
        items: [
          "Dev.to 列表 API 返回的帖子 ~60% 零互动（0 reactions + 0 comments）— 这些是刚发布无人关注的内容",
          "互动门槛 reactions≥1 的效果：222 篇 → 约 80 篇（砍掉 60% 噪音），且剩余帖子全部有社区验证",
          "使用 OR 逻辑：reactions ≥ min_reactions OR comments ≥ min_comments — min_comments 默认 None（不启用），需显式配置才生效",
          "门槛在正文获取之前执行 — 避免对零互动帖子做无意义的 API 调用，节省约 60% 的正文获取请求",
          "与其他 collector 一致：HN 用 min_score，GitHub 用 min_reactions，Lobsters 用 min_score",
        ],
      },
      {
        title: "实测数据（2026-03-05）",
        items: [
          "11 个 source 单次采集总量：184 篇唯一文章",
          "零互动帖子：0 篇（0%）— 优化前为 135 篇（60%）",
          "高互动帖子（≥10r 或 ≥5c）：9 篇（4%）— 优化前为 5 篇（2%）",
          "有正文内容（>200 字符）：182 篇（98%）— 优化前为 46%（且只有 ~100 字符 description）",
          "平均内容长度：2584 字符 — 优化前约 100 字符（description only）",
          "采集耗时：各 source 约 4-11 秒，总计约 90 秒（主要花在正文获取的 API 调用上）",
          "关键词过滤效果：在全文上过滤后去除约 2% 的招聘/求职帖（优化前在 description 上几乎无效）",
        ],
      },
      {
        title: "注意事项",
        items: [
          "正文获取是性能瓶颈 — 每篇帖子一次 HTTP 请求，100 篇需约 35 秒（3 并发 × 0.35s 间隔），不要大幅增加 hot_limit",
          "3 req/s 限速是全局的 — 如果 pipeline 中有多个 Dev.to source 并行执行，需要注意总请求频率",
          "列表 API 的 top 参数单位是「天」— top=1 表示最近 1 天，top=3 表示最近 3 天",
          "tag:help 改用 top=3（原来用 state:rising 无时间限制，会出现 54 天前的旧帖）",
          "state:rising 没有时间边界 — 任何时间的帖子只要最近有新评论都会出现在 rising 中，已弃用",
          "AI 推广帖（~30%）无法通过互动门槛过滤（它们也有 reactions）— 依赖 Stage 1 LLM 从语义层面判断",
          "body_markdown 可能为空字符串 — 此时 fallback 到 description，不会产生空 content",
          "Dev.to comments 没有 score 字段 — top_comments 中 score 固定为 0，不影响下游分析",
        ],
      },
    ],
    sourceNotes: {
      discuss_daily: { signalRate: "~8%", quality: "medium", coverage: "1天", notes: "Tier1 核心讨论帖 — tag=discuss, 偶有高质量讨论（↑38 💬21），但 AI 推广帖占比高" },
      "tag:help": { signalRate: "~15%", quality: "medium", coverage: "3天", notes: "Tier1 用户求助 = 痛点信号 — top=3（3天窗口），帖量少但精准" },
      showdev: { signalRate: "~10%", quality: "medium", coverage: "1天", notes: "Tier1 开发者项目展示 — 竞品分析有价值，AI 项目展示偏多" },
      "tag:startup": { signalRate: "~12%", quality: "medium", coverage: "1天", notes: "Tier1 创业讨论 — SaaS/Fintech/产品文章，12 篇/次" },
      "tag:buildinpublic": { signalRate: "~15%", quality: "medium", coverage: "1天", notes: "Tier1 公开构建 — 独立开发者项目进展，帖量少（4篇/次）但对口" },
      "tag:saas": { signalRate: "~12%", quality: "medium", coverage: "3天", notes: "Tier1 SaaS 讨论 — top=3 补充帖量，23 篇/次" },
      "tag:opensource": { signalRate: "~10%", quality: "medium", coverage: "1天", notes: "Tier1 开源项目 — 25 篇/次，含商业化/维护痛点讨论" },
      "tag:devtools": { signalRate: "~12%", quality: "medium", coverage: "3天", notes: "Tier2 开发工具 — top=3, CLI/IDE/AI 工具相关，14 篇/次" },
      "tag:architecture": { signalRate: "~8%", quality: "medium", coverage: "1天", notes: "Tier2 架构讨论 — 25 篇/次，偏技术博客，偶有设计痛点" },
      "tag:cli": { signalRate: "~10%", quality: "medium", coverage: "3天", notes: "Tier2 CLI 工具 — top=3, 19 篇/次，含开发者工具创意" },
      "tag:performance": { signalRate: "~12%", quality: "medium", coverage: "3天", notes: "Tier2 性能优化 — top=3, 30 篇/次，高互动帖最多（↑13 💬4）" },
    },
  },

  lobsters: {
    label: "Lobsters",
    order: 7,
    apiType: "REST API (public)",
    rateLimit: "无官方文档，实测约 1 req/1.5s 安全；超频触发 429，自动退避重试（10s/20s）",
    authRequired: false,
    language: "en",
    pros: [
      "邀请制社区，帖子质量极高",
      "ask 标签直接提问，痛点密度好",
      "API 简单稳定，无需认证",
      "详情端点返回完整评论树 — 可提取高质量讨论内容供 LLM 分析",
    ],
    cons: [
      "社区规模小，帖子数量有限",
      "hottest 信号率一般 (~8%)",
      "限流较严格 — 详情端点需逐条顺序请求，1.5s 间隔，采集较慢",
      "列表端点不含评论 — 必须额外请求详情端点才能获取评论",
    ],
    howItWorks: [
      {
        title: "API 机制",
        items: [
          "Lobsters 提供公开 REST JSON API，无需认证，User-Agent 标识即可",
          "列表端点：/{type}.json?page=N — type 为 hottest/newest 或 /t/{tag}.json，每页 25 条，返回标题/描述/分数/标签/comment_count，但不含评论内容",
          "详情端点：/s/{short_id}.json — 返回单条帖子的完整信息，包含完整评论树（comments 数组，含 depth/score/comment_plain 字段）",
          "评论只能从详情端点获取 — 这是 Lobsters API 的关键限制，列表端点仅返回 comment_count 计数",
        ],
      },
      {
        title: "采集流程",
        items: [
          "数据来自两个 source：hottest（3 页 ×25 = 最多 75 条）和 ask 标签（2 页 ×25 = 最多 50 条，max_age_hours=336 即 14 天窗口）",
          "Phase 1 — 拉列表页：逐页请求列表端点，页间间隔 1.5s，达到 hot_limit 或无更多数据时停止",
          "Phase 2 — 预过滤：min_score 分数过滤 → max_age_hours 时效过滤 → 关键词过滤（英文关键词匹配）",
          "Phase 3 — 顺序详情拉取：对通过预过滤的候选帖子，逐条请求详情端点获取评论；comment_count=0 的帖子直接跳过（无需请求）；每次请求间隔 1.5s",
          "Phase 4 — 评论提取：从详情端点的 comments 数组中筛选顶级（depth=0）、未删除、score≥1 的评论，按 score 降序取前 15 条",
          "Phase 5 — 构建 CollectedPost：source='lobsters'，community=标签列表，附带 tags 和 flags 元数据",
        ],
      },
      {
        title: "限流与注意事项",
        items: [
          "Lobsters 是小型社区站点，限流比 HN/Reddit 更严格 — 无官方频率限制文档，实测需 ≥1.5s 间隔",
          "列表页和详情页请求均保持 1.5s 间隔，避免触发限流",
          "429 自动重试退避：详情端点遇到 429 后，第 1 次等 10s、第 2 次等 20s，最多重试 2 次",
          "comment_count=0 优化：列表端点已返回评论计数，0 评论的帖子跳过详情请求，显著减少 HTTP 请求数",
          "所有请求携带 User-Agent: OpportunityRadar/0.1 标识",
        ],
      },
    ],
    sourceNotes: {
      hottest: { signalRate: "~8%", coverage: "~3 页 75 篇", quality: "medium", notes: "热门帖，以技术文章链接为主" },
      ask: { signalRate: "~20%", coverage: "~2 页 14 天窗口", quality: "high", notes: "直接提问，有明确需求" },
    },
  },

  producthunt: {
    label: "Product Hunt",
    order: 8,
    apiType: "GraphQL API (token required)",
    rateLimit: "需要 API token，频率限制约 20 req/min（未公开文档），触发 429 后 60s 退避",
    authRequired: true,
    language: "en",
    pros: [
      "产品发布平台，直接反映市场趋势 — 新产品的存在暗示其解决的问题领域有市场需求",
      "6 个 source 单次采集 ~125 条去重后唯一产品（Today 21 + 5 个 Topic 共 ~130，跨 topic 重复约 18%）",
      "评论质量高 — 每条产品最多 20 条评论，含创始人自述、用户真实反馈和功能请求",
      "结构化数据丰富 — 投票数/评分/Featured 状态/分类 Topic 均可用于下游分析加权",
      "min_votes 过滤有效剔除低质量提交（Today≥10 票，Topic≥5 票）",
    ],
    cons: [
      "需要 API token — 在 producthunt.com/v2/oauth/applications 免费申请",
      "信号间接 — PH 是产品营销展示，不像 Reddit/HN 直接表达痛点，需要 Stage 1 LLM 从不同视角评估",
      "频率限制未公开 — 实测 9 个 source 约 18 次 GraphQL 请求会触发 4 次 429",
      "topic 间重复 — 同一产品打多个 tag 导致跨 topic 重复约 18%，依赖下游 source_id 去重",
      "评论含 HTML — 已做 strip 处理，但偶尔有 &nbsp; 等 HTML entity 残留",
    ],
    howItWorks: [
      {
        title: "API 机制",
        items: [
          "使用 Product Hunt v2 GraphQL API — 单一端点 https://api.producthunt.com/v2/api/graphql",
          "认证方式：Bearer Token（在 PH 开发者后台免费申请），配置为 PRODUCTHUNT_TOKEN 环境变量",
          "单次 GraphQL 查询返回：产品名/tagline/description/slug/website + 投票数/评论数/评分 + 最多 3 个 Topic + 最多 20 条评论",
          "分页：cursor-based，每页最多 20 条（API 上限），页间间隔 200ms",
          "排序：固定 order=VOTES（按投票数降序），确保高关注度产品优先",
          "频率限制未公开文档 — 实测约 20 req/min 安全，触发 429 后 sleep 60s（当前不重试，直接返回已获取的数据）",
        ],
      },
      {
        title: "两种采集模式",
        items: [
          "Today 模式（identifier='today'）— 采集过去 24h 内发布的全品类新品，按投票排序取前 40 条",
          "Topic 模式（identifier=topic slug）— 采集过去 7 天内指定分类的产品，按投票排序取前 30 条",
          "两种模式都带 postedAfter 时间窗口参数 — 确保只获取新鲜数据，不会重复采集历史热门",
          "Today 覆盖全品类当日新品（广度），Topic 覆盖特定领域本周热门（深度），两者互补",
        ],
      },
      {
        title: "采集流程（每个 source 独立执行）",
        items: [
          "1. 根据 identifier 确定模式 — today 设 postedAfter=24h前，topic 设 postedAfter=7d前 + topic=slug",
          "2. GraphQL 分页拉取 — 每页 20 条，累计到 hot_limit 上限或无更多数据时停止",
          "3. 投票数过滤 — votesCount < min_votes 的产品直接跳过（Today≥10, Topic≥5）",
          "4. 构建内容 — title='产品名 — tagline'，content='Problem/Solution: description + Metadata: Rating/Categories/Featured'",
          "5. 评论处理 — 最多 20 条评论，strip HTML 标签，截断到 500 字符，空评论丢弃",
          "6. Negative 关键词过滤 — 命中 hiring/job posting/salary 等的产品丢弃（对 PH 几乎无效果）",
          "7. 构建 CollectedPost — source='producthunt', source_id='ph_{id}', community=第一个 topic slug",
        ],
      },
      {
        title: "实测数据（2026-03-05）",
        items: [
          "6 个 source 单次采集总量：153 条原始，去重后 125 条唯一产品",
          "Today：21 条，全部当日（4h ago），平均 76 票，100% 有描述和评论",
          "AI：29 条，4d-6d，平均 321 票 — 最活跃品类",
          "DevTools：30 条，4h-6d，平均 177 票 — 开发工具核心品类",
          "Productivity：30 条，4h-6d，平均 162 票",
          "Open Source：23 条，2d-3d，平均 83 票",
          "SaaS：20 条，1d-3d，平均 75 票",
          "跨 topic 重复 28 条（18%）— 如 Superset 同时出现在 AI/DevTools/Productivity",
          "已测试并淘汰的 topic：No-Code(0条)、Design Tools(0条)、Analytics(0条) — 7 天内产出为零",
        ],
      },
      {
        title: "注意事项",
        items: [
          "PH 数据的信号类型与 Reddit/HN 不同 — 是「市场验证信号」不是「用户痛点表达」，Stage 1 需要不同的评估视角",
          "min_votes 是客户端过滤 — PH GraphQL API 不支持服务端 vote 过滤，必须先拉再过滤，可能导致有效数据少于 hot_limit",
          "评论中创始人自述（maker comment）是最有价值的信号 — 通常包含产品解决的具体问题和目标用户",
          "429 触发后当前不重试 — 已获取的数据会保留，但后续页面的数据丢失，影响 topic 源的完整性",
          "跨 topic 重复由下游 Stage 1 的 source_id 去重处理 — collector 层不做跨源去重",
          "website 字段被 API 返回但未传入 CollectedPost — 如需产品官网链接可从 metadata_extra 扩展",
        ],
      },
    ],
    sourceNotes: {
      today: { signalRate: "~25%", quality: "high", coverage: "24h", notes: "当日新品 21 条/次，投票≥10 过滤，全品类覆盖" },
      "artificial-intelligence": { signalRate: "~30%", quality: "high", coverage: "7d", notes: "29 条/次，平均 321 票，AI 是当前最活跃品类" },
      "developer-tools": { signalRate: "~30%", quality: "high", coverage: "7d", notes: "30 条/次，平均 177 票，开发工具核心品类" },
      productivity: { signalRate: "~20%", quality: "medium", coverage: "7d", notes: "30 条/次，平均 162 票，效率工具" },
      "open-source": { signalRate: "~25%", quality: "high", coverage: "7d", notes: "23 条/次，开源项目，含商业化信号" },
      saas: { signalRate: "~20%", quality: "medium", coverage: "7d", notes: "20 条/次，SaaS 市场趋势" },
    },
  },

  discourse: {
    label: "Discourse",
    order: 9,
    apiType: "REST API (public, per-instance)",
    rateLimit: "各实例独立，通常无硬性限制",
    authRequired: false,
    language: "en",
    pros: [
      "覆盖 7 个高价值技术社区（Obsidian/HuggingFace/Home Assistant/Rust/NixOS/Julia/Zig）",
      "两阶段采集：列表 + 详情 enrichment，enriched 帖子平均 1340 字符正文 + 6-8 条评论",
      "API 公开免费，无需认证，所有实例使用统一 collector",
      "讨论质量高 — 社区成员互动深入，评论含解决方案和技术分析",
    ],
    cons: [
      "每个实例需单独配置 instance_url — 新增实例需手动添加 seed 数据",
      "非 enriched 帖子（0 回复）内容仅有标题，依赖 Stage 1 按标题初筛",
      "部分实例（支持型论坛）回复率低，不适合采集（如 Fly.io/Grafana）",
      "Detail API 请求数取决于有回复的帖子数，采集时间约 10-30 秒",
    ],
    howItWorks: [
      {
        title: "API 机制",
        items: [
          "Discourse 是开源论坛引擎，每个社区运行独立实例，API 格式统一",
          "列表端点：GET {instance_url}/latest.json?order=activity — 返回最近活跃的 30 条帖子，包含标题、excerpt（常为空）、reply_count、like_count 等",
          "详情端点：GET {instance_url}/t/{slug}/{id}.json — 返回完整帖子内容（cooked HTML）和所有回复",
          "用户信息嵌入在列表 API 的 users 数组中，通过 posters[0].user_id 关联",
          "无需认证 — 所有公开论坛的读取端点均可直接访问",
        ],
      },
      {
        title: "两阶段采集流程",
        items: [
          "1. Phase 1 — 列表采集：调用 /latest.json 获取帖子列表",
          "2. 过滤 pinned 帖子（置顶欢迎帖/公告帖，通常数年前创建，纯噪声）",
          "3. 时效过滤：排除创建时间超过 max_age_hours（默认 72h）的老帖，/latest.json 按最后活跃排序会混入被回复的老帖",
          "4. Phase 2 — Detail Enrichment：对 reply_count ≥ min_replies（默认 1）的帖子调详情 API",
          "5. 从详情 API 的 post_stream.posts[0].cooked 提取 OP 完整正文（strip HTML → 截断 3000 字符）",
          "6. 从 post_stream.posts[1:] 提取评论，按 Discourse 内部 score 排序取前 10 条，包含 author/body/likes",
          "7. 并发控制：Semaphore(3) + 每次请求间隔 0.5s，避免触发实例 rate limit",
          "8. 关键词过滤在完整正文上执行（而非仅标题），最终构建 CollectedPost",
        ],
      },
      {
        title: "实例选择标准与当前配置",
        items: [
          "选择标准：日活 ≥5 帖 + 社区讨论型（非纯客服/支持型）+ 产品机会信号价值高",
          "T1 — Obsidian（知识管理工具，插件需求密集）、Hugging Face（AI/ML 工具需求爆发）、Home Assistant（IoT 集成需求）",
          "T2 — Rust Forum（语言工具链）、NixOS（DevOps 工具链）、Julia（数据科学工具）、Zig（新语言生态工具需求）",
          "已排除：Fly.io/Grafana/Docker/PyTorch — 支持型论坛，帖子以「提问等官方回复」为主，72h 内回复率 < 10%",
          "已排除：Swift Forum（偏语言设计讨论）、Elixir Forum（niche 社区）、Discourse Meta（平台自身运维）",
        ],
      },
      {
        title: "实测数据（2026-03-05）",
        items: [
          "7 个实例单次采集总量：117 条帖子",
          "Enriched 帖子（有完整正文+评论）：57 条（49%）",
          "平均内容长度：全部 688 字符，enriched 1340 字符",
          "平均评论数（有评论的帖）：6-8 条",
          "各实例 enrichment 率：Julia 67% > NixOS 60% > Rust 54% > Zig 52% > HA 42% > HF 31% > Obsidian 27%",
          "非 enriched 帖（0 回复）：content 仅标题 ~50 字符，由 Stage 1 标题初筛处理",
        ],
      },
      {
        title: "注意事项",
        items: [
          "excerpt 字段几乎全空 — 实测 7 个实例 117 条帖子 0 条有 excerpt，content 必须依赖 detail enrichment",
          "/latest.json 按最后活跃时间排序（非创建时间）— 被回复的老帖会排在前面，必须用 max_age_hours 过滤",
          "Pinned 帖子必须过滤 — 几乎所有实例都有 2-4 年前的置顶欢迎帖/规则帖",
          "source_id 包含实例域名（discourse_{domain}_{topic_id}）— 防止不同实例的 topic ID 冲突",
          "新增实例前先验证回复率 — 支持型论坛（用户提问等官方回复）的 72h 内回复率通常 < 10%，不适合采集",
          "detail API 返回 cooked（HTML）而非 raw（需认证）— 必须 strip HTML 后使用",
        ],
      },
    ],
    sourceNotes: {
      latest: { signalRate: "~49%", quality: "medium", coverage: "72h", notes: "enriched 帖子有完整正文+评论，其余仅标题" },
    },
  },

  freelancer: {
    label: "Freelancer",
    order: 10,
    apiType: "REST API (public, 无需认证)",
    rateLimit: "无硬性限制，建议控制并发",
    authRequired: false,
    language: "en",
    pros: [
      "独特的付费需求信号 — 「有人愿意花钱解决这个问题」，其他数据源（HN/Reddit/GitHub）均无此维度",
      "76 个技术技能分类过滤（软件开发/AI·ML/基础设施三组），采集层即保证 ~88% 技术相关性",
      "结构化元数据丰富 — 预算（多币种自动换算 USD）、技能标签、竞标数、项目描述、真实时间戳",
      "公开 REST API 零配置 — 无需 API key、无需认证、无需 Playwright",
    ],
    cons: [
      "AI/ML 分类偏宽泛 — Data Analysis 类别会引入少量 Excel/数据录入项目（~12% 非技术噪音由 Stage 1 LLM 兜底过滤）",
      "search 模式的 Freelancer 搜索引擎较为宽松 — 结果与关键词的相关性不如 category 模式精准",
      "$50 USD 预算门槛会过滤掉部分微任务 — 填充率约 66%（请求 80 条实际获得 ~53 条有效数据）",
    ],
    howItWorks: [
      {
        title: "API 机制",
        items: [
          "使用 Freelancer 公开项目搜索 API（/api/projects/0.1/projects/active），无需认证",
          "核心过滤参数 jobs[]：传入技能分类 ID 列表，API 返回至少匹配一个分类的活跃项目",
          "Freelancer 共有 3066 个技能分类，我们从中筛选了 76 个技术相关分类分为三组",
          "API 单次最多返回 50 条，支持 full_description 和 job_details 字段展开",
        ],
      },
      {
        title: "采集模式",
        items: [
          "category:{group} 模式 — 按预定义分类组浏览活跃项目，不传关键词。可用分组：software_dev（34 分类，~1868 项目）、ai_ml（17 分类，~630 项目）、infra_extended（25 分类）、all_tech（76 分类合并）",
          "search:{keyword} 模式 — 关键词搜索 + 自动叠加 all_tech（76 个分类 ID）约束。确保搜索结果限定在技术领域，但 Freelancer 搜索引擎本身匹配较宽松",
          "category 模式相关性 ~100%，search 模式相关性 ~88%。推荐优先使用 category 模式做广泛发现，search 模式用于特定主题",
        ],
      },
      {
        title: "过滤链",
        items: [
          "1. API 层：jobs[] 技术分类过滤 → 只返回包含目标技能的项目",
          "2. 预算门槛：budget_max × exchange_rate < $50 USD 的项目直接丢弃（消除 $2-$8 微任务噪音）",
          "3. KeywordFilter：negative 关键词过滤（hiring/salary 等求职类词汇）",
          "4. Score 计算：score = budget_max_usd + bid_count × 10（高竞标数 = 高需求热度）",
          "5. Stage 1 LLM：最终判断是否具有真正的机会信号（兜底过滤剩余 ~12% 非技术噪音）",
        ],
      },
      {
        title: "注意事项",
        items: [
          "预算多币种换算：API 返回 exchange_rate 字段（1 本币 = X USD），自动换算后以 USD 比较和排序",
          "ai_ml 分类组包含 Data Analysis (ID 1420)，该分类在 Freelancer 上常被 Excel/数据录入项目使用，是非技术噪音的主要来源",
          "跨数据源去重：同一项目可能同时出现在 ai_ml 和 software_dev 中（实测 ~5 条重复），由 pipeline 层 source_id 去重处理",
          "填充率约 66%：设定 hot_limit=30 时实际获得 ~20 条（因预算门槛过滤），这是预期行为",
        ],
      },
    ],
    sourceNotes: {
      "category:ai_ml": { signalRate: "~88%", quality: "medium", coverage: "实时", notes: "AI/ML/数据科学需求，17 个分类覆盖。含少量 Excel/数据录入噪音（Data Analysis 分类偏宽泛）" },
      "category:software_dev": { signalRate: "~95%", quality: "high", coverage: "实时", notes: "核心软件开发需求，34 个分类覆盖。Python/JS/React/Node/Web Dev 等，相关性最高" },
      "search:chrome extension": { signalRate: "~70%", quality: "medium", coverage: "实时", notes: "Chrome 扩展相关搜索 + all_tech 分类约束。Freelancer 搜索引擎匹配较宽松，部分结果偏离主题" },
    },
  },

  lemmy: {
    label: "Lemmy",
    order: 11,
    apiType: "REST API (public, per-instance)",
    rateLimit: "各实例独立，无硬性限制，建议控制并发",
    authRequired: false,
    language: "en",
    pros: [
      "联邦制 Reddit 替代品，完全免费无需 API key — 零配置即可运行",
      "10 个社区横跨 3 个实例（lemmy.world/lemmy.ml/programming.dev），覆盖通用技术、自托管、编程、Linux、开源、隐私等领域",
      "单次采集约 93 篇帖子 + 913 条评论 — 高互动帖自动拉取评论（comment_threshold≥5），67% 的帖子有评论数据",
      "四层过滤链：置顶帖 → 时效性(48-72h) → 互动门槛(min_score) → 关键词过滤，有效去除陈旧/低质/置顶帖噪音",
      "selfhosted 社区是工具需求金矿 — 帖子正文率 92%，评论常见 'I've been trying...' 等真实痛点表达",
    ],
    cons: [
      "社区规模远小于 Reddit — technology 社区 82K 订阅（Reddit r/technology 1500万），帖子总量有限",
      "programming.dev 语言专属社区（Rust/Python/Godot）产出极低 — 72h 内仅 1-2 帖，几乎无正文和评论",
      "大量 link-type 帖子无正文 — technology 社区仅 47% 帖子有正文（>50字符），纯链接帖标题是唯一信号",
      "每个实例需单独配置 instance_url — 不同实例社区同名但内容不同，需选对实例",
      "评论抓取增加 HTTP 请求 — 每个高互动帖额外 1 次 API 调用，10 个社区约 30-50 次额外请求",
    ],
    howItWorks: [
      {
        title: "API 机制",
        items: [
          "Lemmy 是联邦制论坛引擎（ActivityPub 协议），每个实例运行独立 API，格式统一",
          "帖子列表端点：GET {instance_url}/api/v3/post/list?community_name=xxx&sort=Hot&limit=50",
          "搜索端点：GET {instance_url}/api/v3/search?q=xxx&type_=Posts&sort=Hot — 支持跨社区关键词搜索",
          "评论端点：GET {instance_url}/api/v3/comment/list?post_id=xxx&sort=Hot&limit=10&max_depth=1",
          "无需任何认证 — 所有公开实例的读取端点均可直接访问",
          "每个实例独立运维，频率限制各不相同，目前未遇到明确限流",
        ],
      },
      {
        title: "三个采集实例",
        items: [
          "lemmy.world — 最大实例，technology(82K订阅/17K月活) + selfhosted(57K/7K) 两个 T1 社区，帖子互动量最高（均分 215）",
          "lemmy.ml — Lemmy 官方实例，linux(64K/5.5K) + opensource(45K/4.5K) + privacy(47K/7.8K) 社区，偏 FOSS/隐私向",
          "programming.dev — 编程专属实例，programming(26K/3.5K) 是主力，webdev/rust/python/godot 产出较低但帖子精准",
          "注意：同名社区在不同实例内容完全不同 — 如 lemmy.ml/programming 几乎无活跃（月活极低），需用 programming.dev 的",
        ],
      },
      {
        title: "采集流程",
        items: [
          "1. 调用 /api/v3/post/list 获取帖子列表 — 取前 hot_limit 条（T1: 25-30, T2: 20）",
          "2. 置顶帖过滤 — featured_community=true 或 featured_local=true 的帖子直接跳过（如 selfhosted 的 2.7 年前欢迎帖）",
          "3. 时效性过滤 — 解析 published 时间戳，超过 max_age_hours（T1: 48h, T2: 72h）的帖子丢弃",
          "4. 互动门槛过滤 — score（upvotes - downvotes）低于 min_score 的帖子丢弃（T1: 5-10, T2: 2-5）",
          "5. Negative 关键词过滤 — 标题+正文命中 hiring/job posting/salary 等关键词的帖子丢弃",
          "6. 评论抓取（仅高互动帖）— comments ≥ comment_threshold（默认5）的帖子，调 /api/v3/comment/list 获取 Top 10 评论",
          "7. 评论并发控制 — Semaphore(5) 限制并发，跳过 deleted/removed 评论",
          "8. 构建 CollectedPost — source='lemmy', community='lemmy/{community_name}', language='en'",
        ],
      },
      {
        title: "实测数据（2026-03-05）",
        items: [
          "10 个社区单次采集总量：93 篇帖子",
          "Technology: 30篇，均分 315，26篇有评论（559条），年龄 1-48h — 产出最大",
          "Selfhosted: 12篇，均分 102，9篇有评论（80条），正文率 92% — 质量最高",
          "Programming: 7篇，均分 70，4篇有评论（34条），年龄 14-69h — 讨论质量好但量少",
          "Linux: 12篇，均分 38，10篇有评论（100条）— 工具需求讨论多",
          "Open Source: 7篇，均分 91，4篇有评论（37条）— 开源项目发布+贡献讨论",
          "Privacy: 13篇，均分 116，8篇有评论（98条）— 隐私工具替代方案需求密集",
          "WebDev/Rust/Python/Godot: 共 12篇，产出低但成本也低（各 1 次 API 调用）",
          "整体：正文率 57%，评论率 67%，总评论 913 条",
        ],
      },
      {
        title: "注意事项",
        items: [
          "置顶帖必须过滤 — selfhosted 社区有 2.7 年前的置顶欢迎帖（score=488），不过滤会浪费 LLM token",
          "Hot 排序包含置顶帖 — Lemmy 的 Hot 排序不自动排除 featured 帖子，与 Reddit 行为一致，需客户端检查 featured_community/featured_local 字段",
          "link-type 帖子无正文 — technology 社区 53% 的帖子 body 为空（纯外链分享），此时 content 回退到 title，信息量有限",
          "不同实例的 API 响应速度差异大 — lemmy.world 通常 <2s，小实例偶尔 5-10s，已设 20s 超时",
          "评论 score 含义与 Reddit 一致 — upvotes - downvotes，可作为评论质量信号",
          "Rust/Python/Godot 社区 72h 内仅 1-2 帖 — 保留因为成本极低（1 次 API 调用），偶尔出现高质量讨论帖",
          "跨实例不去重 — 联邦协议下同一帖子可能出现在多个实例（ap_id 字段标识原始来源），但实测重复极少",
        ],
      },
    ],
    sourceNotes: {
      "community:technology": { signalRate: "~15%", quality: "high", coverage: "48h", notes: "T1 最大社区 — 30篇/次，均分 315，通用技术讨论，link-type 多但评论价值高" },
      "community:selfhosted": { signalRate: "~25%", quality: "high", coverage: "48h", notes: "T1 核心社区 — 12篇/次，正文率 92%，工具需求/替代方案讨论金矿" },
      "community:programming": { signalRate: "~15%", quality: "medium", coverage: "72h", notes: "T1 — 7篇/次，programming.dev 实例，讨论质量高但量少" },
      "community:linux": { signalRate: "~15%", quality: "medium", coverage: "48h", notes: "T1 — 12篇/次，Linux 工具链需求，评论互动活跃" },
      "community:opensource": { signalRate: "~20%", quality: "medium", coverage: "48h", notes: "T1 — 7篇/次，开源项目发布和贡献讨论" },
      "community:privacy": { signalRate: "~20%", quality: "medium", coverage: "72h", notes: "T2 — 13篇/次，隐私工具替代方案需求密集" },
      "community:webdev": { signalRate: "~10%", quality: "medium", coverage: "72h", notes: "T2 — 7篇/次，Web 开发工具讨论" },
      "community:rust": { signalRate: "待验证", quality: "low", coverage: "72h", notes: "T2 — 1篇/次，产出极低，保留观察" },
      "community:python": { signalRate: "待验证", quality: "low", coverage: "72h", notes: "T2 — 2篇/次，产出极低，保留观察" },
      "community:godot": { signalRate: "待验证", quality: "low", coverage: "72h", notes: "T2 — 2篇/次，产出极低，保留观察" },
    },
  },

  juejin: {
    label: "Juejin 掘金",
    order: 12,
    apiType: "Search API + Hot Ranking API + Comment API",
    rateLimit: "无硬性限制，单次采集约 100 次 API 调用",
    authRequired: false,
    language: "zh",
    pros: [
      "中文最大开发者社区 — 搜索 API 支持按关键词精准搜索痛点（踩坑/求推荐/替代品等）和趋势（AI Agent/MCP 等）",
      "三模式架构 — Search（痛点+趋势） + Hot Ranking（热榜） + Cate Feed（分类订阅），多维度覆盖",
      "评论 API 公开可用 — 评论内容对机会发现价值极高（用户真实反馈 > 文章正文）",
      "Hot 排序自带质量过滤 — Search API sort_type=2 返回的帖子天然高互动，无需额外阈值",
      "所有 API 免费无认证 — POST 请求即用，无 token 无频率限制",
    ],
    cons: [
      "文章正文获取受限 — article/detail API 需要认证，只能使用 brief_content（~100字摘要）+ 评论作为内容",
      "以技术博客为主 — 痛点表达较间接（踩坑记录、工具推荐），不像 Reddit/HN 直接提问",
      "搜索结果时效性不可控 — Search API 按热度排序可能返回数月前的文章",
      "Cate Feed 推荐算法导致时效混乱 — sort_type=200（推荐）可返回 9h~349天前的内容，已弃用",
    ],
    howItWorks: [
      {
        title: "三模式路由架构",
        items: [
          "JuejinCollector.collect() 根据 identifier 前缀路由到不同模式：search:* → 搜索模式，hot:* → 热榜模式，cate:* → 分类订阅模式",
          "所有模式共享 _seen_ids: set[str] 实例级去重 — 同一篇文章跨模式只采集一次",
          "所有模式共享 _fetch_comments() — Semaphore(5) 并发拉取评论，每次请求间隔 0.2s",
          "评论映射为 top_comments 格式：{author, body(≤500字), score(digg_count)}",
        ],
      },
      {
        title: "Mode 1: Search API（主力信号源）",
        items: [
          "API: POST search_api/v1/search，search_type=2（文章），sort_type=2（热度排序）",
          "两组搜索源：search:pain_points（踩坑/求推荐/替代品/太贵了/有没有工具/不好用/有没有更好的）和 search:trends（AI Agent/MCP/RAG/Tauri/Rust/LLM）",
          "每个关键词最多返回 20 条，per_query_limit=8 防止单个热门话题垄断结果",
          "pain_points 不设 min_views — 痛点帖天然阅读量低（吐槽帖不是教程），强制阈值会丢信号",
          "trends 设 min_views=100 — 趋势文章普遍高阅读量，100 阅读只过滤噪声",
          "Hot 排序已提供隐式质量过滤，无需额外互动门槛",
        ],
      },
      {
        title: "Mode 2: Hot Ranking API（趋势补充）",
        items: [
          "API: GET content_api/v1/content/article_rank?category_id={id}&type=hot",
          "返回指定分类的热门文章排行（最多 50 篇），带 hot_rank/view/digg/comment_count",
          "数据结构与 cate_feed 不同 — content 字段而非 article_info，需独立解析",
          "热门文章隐含时效性 — 热度排行自然偏向近期内容，无需时间过滤",
          "当前配置：hot:all（综合热榜 top 30）+ hot:ai（AI 热榜 top 20）",
        ],
      },
      {
        title: "Mode 3: Cate Feed（已停用，代码保留）",
        items: [
          "API: POST recommend_api/v1/article/recommend_cate_feed，sort_type=200（推荐算法排序）",
          "问题：推荐算法返回 9h~8379h（349天）前的混合内容，时效极差",
          "即使加 max_age_hours=72 + min_views=50 过滤，3 个分类仅产出 4 篇 — 性价比极低",
          "已从 seed 配置中移除（7 sources → 4 sources），但 collector 代码保留以备未来排序算法改善后复用",
        ],
      },
      {
        title: "内容策略与注意事项",
        items: [
          "article/detail API 需要认证（err_no=2 参数错误）— 无法获取文章全文",
          "内容组成：brief_content（~100字摘要）+ 最多 10 条评论 — 评论对痛点发现比正文更有价值",
          "Stage 1 LLM 分析 title + brief + comments 组合文本，三者互补",
          "单次完整采集约 100 次 API 调用（20 search + 2 hot + ~50-80 comments），耗时约 30-40s",
          "OpenClaw 等热门开源项目踩坑帖会集中出现 — per_query_limit 已缓解但不能完全消除",
        ],
      },
    ],
    sourceNotes: {
      "search:pain_points": { signalRate: "~25%", quality: "high", coverage: "热度排序（非时间）", notes: "Tier1 主力 — 7 个痛点关键词，17 篇/次，无 min_views 保留低阅读量真实痛点" },
      "search:trends": { signalRate: "~15%", quality: "medium", coverage: "热度排序（非时间）", notes: "Tier1 — 6 个趋势关键词，17 篇/次，min_views=100 过滤噪声" },
      "hot:all": { signalRate: "~10%", quality: "medium", coverage: "实时热榜", notes: "Tier1 综合热榜 — 29 篇/次，80% 有评论，高互动（456-5070 views）" },
      "hot:ai": { signalRate: "~12%", quality: "medium", coverage: "实时热榜", notes: "Tier2 AI 热榜 — 13 篇/次，92% 有评论，高互动（1113-10246 views）" },
    },
  },

  sspai: {
    label: "SSPAI 少数派",
    order: 13,
    apiType: "REST API (public, 3 endpoints)",
    rateLimit: "无硬性限制；采集侧 Semaphore(3) + 0.3s 间隔",
    authRequired: false,
    language: "zh",
    pros: [
      "中文效率工具/生产力社区标杆，文章质量高",
      "Tag API 精准获取垂直领域内容（效率工具、AI、知识管理）",
      "Matrix 社区帖量大（30 篇/页），覆盖独立开发者和工具作者",
      "Detail API 可获取全文 + 标签，对高互动文章做内容充实",
    ],
    cons: [
      "Tag 产出稀疏：每个 tag 约 1-2 篇/周，需 30 天窗口积累",
      "Matrix 信噪比 ~53%，生活类内容较多（依赖 Stage 1 LLM 过滤）",
      "评论 API 需登录，无法获取用户讨论",
      "Homepage 硬限 10 篇且生活类居多，信号价值低",
    ],
    howItWorks: [
      {
        title: "三模式路由（identifier 前缀）",
        items: [
          "tag:{tag_name} → Tag API 分页采集（/article/tag/page/get），每页 10 篇，自动翻页直到 hot_limit",
          "matrix → Matrix API 单次请求（/article/matrix/page/get），每页最多 30 篇社区帖",
          "home → Homepage API（/article/index/page/get），硬限 10 篇编辑推荐",
          "三种模式共享一个 _seen_ids 集合，同一 pipeline run 内跨模式自动去重",
        ],
      },
      {
        title: "采集流程（以 Tag 模式为例）",
        items: [
          "1. 按 offset=0,10,20... 分页拉取 Tag API，直到收满 hot_limit 或无更多数据",
          "2. 去重过滤 — 检查 _seen_ids，跳过已被其他模式采集的文章",
          "3. 时效过滤 — released_time 超过 max_age_hours 的文章跳过（tag 用 720h/30 天）",
          "4. 关键词过滤 — title + summary 命中 negative 关键词的文章被丢弃",
          "5. Detail 充实 — 满足条件的文章（like≥10 或 comment≥5）并发请求 Detail API",
          "6. Detail API 返回 HTML 全文（strip 后截取 1500 字）+ tags 数组，失败则降级到 summary",
          "7. 构建 CollectedPost — author 从 article.author.nickname 提取（修复了旧版始终为空的 bug）",
        ],
      },
      {
        title: "Detail 充实机制",
        items: [
          "仅 tag 和 matrix 模式启用（home 模式不做，优先级低）",
          "触发条件：like_count ≥ 10 OR comment_count ≥ 5",
          "并发控制：Semaphore(3)，每次请求后 sleep 0.3s",
          "充实内容：HTML body → 纯文本（截取 1500 字） + tags 标签数组",
          "失败降级：Detail 请求异常时回退到列表 API 的 summary 字段",
        ],
      },
      {
        title: "实测数据（2026-03-05）",
        items: [
          "tag:效率工具 — 4 篇/30 天（API 返回 10 篇，6 篇超龄被过滤）",
          "tag:AI — 12 篇/30 天（最活跃 tag，高质量 37♥ 文章）",
          "tag:知识管理 — 12 篇/30 天（产量最高 tag，工具类强相关）",
          "matrix — 29 篇（年龄范围 11h-227h，53% 科技相关）",
          "home — 7 篇（编辑推荐，生活类居多）",
          "合计 64 篇去重后（旧版仅 10 篇，提升 6.4x）",
        ],
      },
      {
        title: "注意事项",
        items: [
          "Tag API 极其稀疏 — 每个 tag 仅约 1-2 篇/周新文章，max_age_hours 需设 720h (30 天)",
          "tag:编程 已被移除 — 实测全是 Python 潮流周刊转发，零独立价值且与 AI tag 重复",
          "Matrix 生活类内容较多（失业指南、花粉症等），需依赖 pipeline Stage 1 LLM 过滤",
          "view_count 在列表 API 中始终返回 0，已从 metadata_extra 中移除",
          "评论 API（/comment/）需要登录 cookie，当前无法获取，top_comments 始终为空",
        ],
      },
    ],
    sourceNotes: {
      "tag:效率工具": { signalRate: "~40%", quality: "high", coverage: "~30 天", notes: "核心 tag，效率工具深度评测，产出稀疏但质量高" },
      "tag:AI": { signalRate: "~60%", quality: "high", coverage: "~30 天", notes: "最活跃 tech tag，AI 工具/工作流文章" },
      "tag:知识管理": { signalRate: "~50%", quality: "high", coverage: "~30 天", notes: "产量最高 tag，Obsidian/Notion 等工具强相关" },
      matrix: { signalRate: "~53%", quality: "medium", coverage: "~10 天", notes: "社区帖量大但信噪比一般，含独立开发者和工具作者内容" },
      home: { signalRate: "~10%", quality: "low", coverage: "~3 天", notes: "编辑推荐，生活类居多，仅作补充" },
    },
  },

  rss: {
    label: "RSS",
    order: 14,
    apiType: "RSS/Atom Feed (feedparser)",
    rateLimit: "取决于源站，无统一限制",
    authRequired: false,
    language: "mixed",
    pros: [
      "覆盖无 API 的高质量站点 — 21 个源覆盖中英文创业/技术/独立开发生态",
      "英文 T1 源信号强：SaaStr(SaaS商业痛点)、TechCrunch(创业融资)、Lenny's(产品策略)、Pragmatic Engineer(工程痛点)",
      "技术生态周刊聚合趋势：JS/Go/Rust/Python Weekly 追踪各语言生态工具需求",
      "思想领袖博客捕捉方向性信号：Martin Fowler、DHH、Benedict Evans、Stratechery",
      "双语关键词过滤：按源语言自动选择 en/zh 负面关键词过滤器",
      "时效性过滤（max_age_hours）：日更源 3 天、周更源 14 天、博客 60 天，避免处理过期内容",
    ],
    cons: [
      "无互动数据 — score=0, num_comments=0, top_comments=[]，LLM 无法判断需求热度",
      "单向内容 — RSS 提供编辑/作者输出的文章，非用户讨论中的痛点，与 HN/Reddit 互补但信号类型不同",
      "部分源为 title-only（InfoQ 中文、TLDR Tech）— feed 不含正文，Stage 1 仅能依据标题判断",
      "中文源受限 — RSSHub 公共实例 403，36氪/极客公园/开源中国等需自建 RSSHub 才能接入",
      "周刊/newsletter 类内容含多话题聚合 — 一篇文章涵盖 10+ 主题，LLM 需拆解才能精准匹配用户兴趣",
    ],
    howItWorks: [
      {
        title: "采集流程",
        items: [
          "1. 构建 Feed URL — 直连 URL（https://...）直接请求；RSSHub 路由（如 36kr/news）前缀 rsshub_url 配置",
          "2. HTTP 获取 — httpx AsyncClient, 30s 超时, follow_redirects=True, UA: OpportunityRadar/0.1",
          "3. feedparser 解析 — 支持 RSS 2.0 / Atom / RDF 格式，容错 bozo 解析（有 entries 则继续）",
          "4. 时效过滤 — 丢弃 posted_at 早于 max_age_hours 的条目（日更 72h / 周更 336h / 博客 1440h）",
          "5. 标题去重 — 同一 feed 内按标题去重（Lenny's 等 newsletter 有预览版+完整版重复条目）",
          "6. 关键词过滤 — 仅对标题做负面关键词匹配（非全文），避免周刊正文某段落触发误杀",
          "7. 构建 CollectedPost — source='rss', community=域名或RSSHub路由, score=0, num_comments=0",
        ],
      },
      {
        title: "关键词过滤策略",
        items: [
          "双语过滤器 — keyword_filters={'en': en_filter, 'zh': zh_filter}，按 source_config.language 选取",
          "仅对标题过滤 — 周刊/newsletter 全文含多话题（如阮一峰周刊含'招聘'板块），全文过滤会误杀整篇",
          "只做负面排除 — should_keep() 只检查 negative 关键词，不要求 positive 匹配（RSS 内容多为编辑精选，标题本身即信号）",
          "英文负面词：hiring, job posting, salary, interview, resume, looking for work, job hunt",
          "中文负面词：招聘/求职/面试/简历/二手/转让/梯子/翻墙/追剧/游戏推荐/签到/租房 等",
        ],
      },
      {
        title: "时效性分层",
        items: [
          "日更源（72h = 3 天）：InfoQ 中文、TLDR Tech、TechCrunch Startups、InfoQ EN、Hacker Noon SaaS",
          "周更源（336h = 14 天）：阮一峰、小众软件、Changelog、SaaStr、Lenny's、JS/Go/Rust/Python Weekly、Stratechery",
          "博客源（1440h = 60 天）：Pragmatic Engineer、YC Blog、ThoughtWorks、Benedict Evans、Martin Fowler、DHH",
          "设计原则 — 时间窗口匹配源的发布节奏，低频源需更长窗口避免经常空采集",
        ],
      },
      {
        title: "Title-only 源处理",
        items: [
          "InfoQ 中文和 TLDR Tech 的 feed 只提供标题，content 字段为空或极短（<10 chars）",
          "已在 config 中标注 content_mode: 'title_only'，下游 pipeline 可据此调整 LLM prompt",
          "这类源的价值在于标题本身即为编辑精选的趋势信号（如 'OpenClaw 热潮下，团队级 AI Coding 怎么落地？'）",
        ],
      },
      {
        title: "注意事项",
        items: [
          "source_id 长度限制 — 超过 250 字符的 source_id 自动 MD5 哈希（RSS URL 可能很长）",
          "错误降级 — HTTP 错误或解析失败返回空列表 []，不阻断 pipeline",
          "RSSHub 公共实例 (rsshub.app) 返回 403 — 需自建 RSSHub Docker 实例才能接入中文源（36氪/极客公园/开源中国等）",
          "新增源前用 scripts/test_rss_live.py 验证：检查 feed 可达性、内容是否有正文、时效性是否合理",
          "Hacker Noon 使用 tagged/saas 子 feed 而非通用 feed — 通用 feed 噪音大（文学评论/加密货币/地缘政治混入）",
          "Pragmatic Engineer 更新频率低（~月更）— 60 天窗口仍可能偶尔空采集，这是正常的",
        ],
      },
      {
        title: "实测数据（2026-03-05）",
        items: [
          "单次采集总量：140 篇（21 源），误过滤仅 4 篇",
          "中文源：3 个活跃，31 篇（阮一峰 1、InfoQ 中文 20、小众软件 10）",
          "英文源：18 个活跃，109 篇",
          "内容丰富度 Top 5：Benedict Evans avg 23K chars、This Week in Rust 13K、SaaStr 11K、Hacker Noon SaaS 10K、JavaScript Weekly 7K",
          "高质量标题示例：'I replaced a $120/year micro-SaaS in 20 minutes with LLM-generated code'(Pragmatic Engineer)、'We Have 30 AI Agents in Production. Here Are the Top 5 Issues No One Talks About'(SaaStr)",
          "采集耗时：约 20-30 秒（21 个源并行 HTTP 请求）",
        ],
      },
      {
        title: "待办：自建 RSSHub 后可解锁的中文源",
        items: [
          "36氪：36kr/newsflashes（实时快讯）、36kr/news（深度文章）",
          "创业邦：cyzone/14（创投频道）、cyzone/13（科技频道）",
          "极客公园：geekpark（首页）、geekpark/304（AI 新浪潮）",
          "开源中国：oschina/news/9998（开源资讯）、oschina/news/4（AI & 大模型）",
          "品玩：pingwest/status（实时要闻）",
          "爱范儿：ifanr/digest（快讯）",
          "IT之家：ithome/ranking/24h（24小时热榜）",
          "SegmentFault：segmentfault/channel/frontend（前端频道）",
        ],
      },
    ],
    sourceNotes: {
      // ── Chinese ──
      "https://www.ruanyifeng.com/blog/atom.xml": { signalRate: "~10%", quality: "medium", coverage: "~14 天", notes: "周更周刊，含工具推荐+技术科普，每期 1 篇进入 pipeline" },
      "https://www.infoq.cn/feed": { signalRate: "~5%", quality: "medium", coverage: "~3 天", notes: "title-only, 日更 20 篇，标题即趋势信号" },
      "https://feeds.appinn.com/appinns/": { signalRate: "~30%", quality: "high", coverage: "~14 天", notes: "独立/小众软件发现，工具测评+用户需求讨论" },
      // ── English T1 ──
      "https://tldr.tech/rss": { signalRate: "~15%", quality: "medium", coverage: "~3 天", notes: "title-only, 日更聚合摘要，broad tech signal" },
      "https://changelog.com/news/feed": { signalRate: "~40%", quality: "high", coverage: "~14 天", notes: "开源/开发者生态策展，周更但内容密度高" },
      "https://saastr.com/feed/": { signalRate: "~60%", quality: "high", coverage: "~14 天", notes: "SaaS 商业痛点直击，avg 11K chars 深度分析" },
      "https://techcrunch.com/category/startups/feed/": { signalRate: "~25%", quality: "high", coverage: "~3 天", notes: "创业/融资趋势，日更 14 篇" },
      "https://blog.pragmaticengineer.com/rss/": { signalRate: "~50%", quality: "high", coverage: "~60 天", notes: "低频高质量，工程痛点+行业分析，avg 10K chars" },
      "https://feed.infoq.com/": { signalRate: "~20%", quality: "medium", coverage: "~3 天", notes: "企业技术趋势，日更 15 篇" },
      "https://hackernoon.com/tagged/saas/feed": { signalRate: "~40%", quality: "medium", coverage: "~3 天", notes: "SaaS 垂直子 feed，比通用 feed 噪音低很多" },
      "https://www.ycombinator.com/blog/rss": { signalRate: "~30%", quality: "high", coverage: "~60 天", notes: "YC 生态信号，更新少但每篇指示创业方向" },
      "https://www.lennysnewsletter.com/feed": { signalRate: "~50%", quality: "high", coverage: "~14 天", notes: "产品/增长策略，1.1M 订阅者，有标题去重" },
      // ── English T2 ──
      "https://javascriptweekly.com/rss": { signalRate: "~20%", quality: "medium", coverage: "~14 天", notes: "JS 生态周刊，工具/框架变动信号" },
      "https://golangweekly.com/rss": { signalRate: "~20%", quality: "medium", coverage: "~14 天", notes: "Go 生态周刊，基础设施工具需求" },
      "https://this-week-in-rust.org/atom.xml": { signalRate: "~15%", quality: "medium", coverage: "~14 天", notes: "Rust 生态周刊，含 hiring 板块但只过滤标题" },
      "https://pycoders.com/feed": { signalRate: "~20%", quality: "medium", coverage: "~14 天", notes: "Python 生态周刊，AI/ML 工具链信号" },
      "https://www.thoughtworks.com/rss/insights.xml": { signalRate: "~25%", quality: "medium", coverage: "~60 天", notes: "ThoughtWorks 洞察，Technology Radar 方向标" },
      "https://www.ben-evans.com/benedictevans?format=RSS": { signalRate: "~30%", quality: "high", coverage: "~60 天", notes: "战略级科技分析，低频但 avg 23K chars" },
      "https://martinfowler.com/feed.atom": { signalRate: "~30%", quality: "high", coverage: "~60 天", notes: "软件工程实践+AI开发方法论，高影响力" },
      "https://world.hey.com/dhh/feed.atom": { signalRate: "~25%", quality: "medium", coverage: "~60 天", notes: "独立开发/Bootstrap 哲学，观点犀利有争议" },
      "https://stratechery.com/feed/": { signalRate: "~35%", quality: "high", coverage: "~14 天", notes: "科技商业策略，部分内容 paywall 但标题+摘要可用" },
    },
  },

  jike: {
    label: "Jike 即刻",
    order: 15,
    apiType: "REST API (token required)",
    rateLimit: "无官方文档；建议 Semaphore(3) + 0.3s 间隔",
    authRequired: true,
    language: "zh",
    pros: [
      "中文开发者/创业者聚集，AI工具、独立开发话题活跃",
      "搜索 API 直接定位痛点关键词，信噪比远高于话题浏览",
      "评论采集已支持（comments/listPrimary），94% 帖子有评论",
      "7 天时效过滤避免采集到数年前的旧帖",
    ],
    cons: [
      "需要 refresh token（手动从 App 扫码获取，脚本: scripts/jike_auth.py）",
      "搜索 API 每个关键词返回量有限（7天内通常 2-10 帖），总量依赖关键词数量",
      "微博体短文本为主，信息密度低于 HN/Reddit 等长文社区",
      "约 25% 搜索结果是非技术内容（生活吐槽等），依赖 Stage 1 LLM 过滤",
    ],
    howItWorks: [
      {
        title: "采集模式",
        items: [
          "纯搜索驱动 — 所有 source 都使用 search:关键词 模式，不再使用话题圈（话题圈内容以鸡汤/新闻为主，几乎无痛点信号）",
          "搜索端点：POST /1.0/search/integrate — 返回 items 列表，需过滤 type=='ORIGINAL_POST'（排除 TOPIC/USER_SECTION/SECTION_HEADER 等）",
          "两层关键词体系：核心层（6词 × 20帖）聚焦高信噪比痛点词，扩展层（4词 × 10帖）覆盖更广泛的创业者生态",
          "话题模式仍然保留（identifier 不带 search: 前缀即走话题 API），但不推荐使用",
        ],
      },
      {
        title: "采集流程（search 模式）",
        items: [
          "1. Token 管理 — access_token 缓存在 .jike_tokens.json，过期后自动用 refresh_token 换取新 token（401 触发）",
          "2. 搜索分页 — 每个关键词调用搜索 API，cursor 分页（loadMoreKey），最多 3 页 × 50 条/页 = 150 条上限",
          "3. 类型过滤 — 搜索返回混合类型（帖子/话题/用户），只保留 type=='ORIGINAL_POST'",
          "4. 时效过滤 — 丢弃 posted_at 超过 max_age_hours（默认 168h = 7天）的帖子，在评论采集前执行以节省 API 调用",
          "5. 关键词过滤 — negative 关键词过滤（招聘/二手/游戏/翻墙等），同样在评论采集前执行",
          "6. 并发评论采集 — 仅对 commentCount > 0 的帖子拉取评论，Semaphore(3) 限并发，每次间隔 0.3s",
          "7. 构建 CollectedPost — source='jike', community='jike/search:关键词', language='zh'",
        ],
      },
      {
        title: "评论采集",
        items: [
          "端点：POST /1.0/comments/listPrimary — 返回顶级评论（level=1），不含回复串",
          "参数：{targetId: post_id, targetType: 'ORIGINAL_POST', limit: 10}",
          "评论字段：content（截断 500 字）、user.screenName、likeCount",
          "条件采集 — 只对 commentCount > 0 的帖子发起请求，避免空请求浪费",
          "备用端点 /1.0/comments/list 返回全部评论（含回复），当前未使用",
          "实测：94% 搜索帖子有评论，平均每帖 3-4 条评论体",
        ],
      },
      {
        title: "关键词选择（经实测验证 2026-03-05）",
        items: [
          "核心层（高信噪比，每词 20 帖）：难用 / 有没有工具 / 效率工具 / 愿意付费 / AI工具 / 独立开发",
          "扩展层（中等信噪比，每词 10 帖）：不好用 / AI工作流 / 踩坑 / 一人公司",
          "已淘汰关键词（噪音过大）：替代品（1283天旧帖）、太贵了（生活消费吐槽）、值得买（年货推荐）、有什么好用的（无关热帖）、折腾了半天（非技术用语）、求推荐（拖把/杂志推荐）、产品吐槽（无实际结果）",
          "关键词需要定期复查 — 即刻是社交平台，热点话题轮换快，用 scripts/test_jike_live.py 验证效果",
        ],
      },
      {
        title: "实测数据（2026-03-05）",
        items: [
          "单次采集总量：44 篇去重后唯一帖子（7天窗口），跨关键词重复仅 1 条",
          "帖子分布：AI工具=8, 一人公司=10, 有没有工具=6, 效率工具=5, AI工作流=4, 独立开发=3, 难用/愿意付费/不好用/踩坑 各 2-3",
          "内容质量：75% 有技术/产品上下文，41% 同时含机会信号 + 技术上下文（高质量帖 ~18 篇）",
          "评论覆盖：158 条评论体，94% 帖子有评论被采集",
          "典型高质量帖：「openclaw工具调用经常失败」⬆️47 💬35、「独立开发老哥锤美团抄袭」⬆️37 💬18、「智能的东西真的不好用」⬆️23 💬15",
          "采集耗时：约 30-40 秒（10 个关键词 × 搜索 + 评论并发）",
        ],
      },
      {
        title: "注意事项",
        items: [
          "refresh_token 有效期未知 — 建议定期检查 token 是否仍有效，失效后需用 scripts/jike_auth.py 重新扫码获取",
          "搜索 API 返回结构是扁平的 — post 数据直接在 item 顶层（content/user/likeCount 等），无嵌套",
          "搜索结果按「相关性」排序 — 不是按时间排序，因此需要时效过滤来丢弃旧帖",
          "即刻可能有未公开的频率限制 — 当前 Semaphore(3) + 0.3s 间隔比较保守，未触发过限流",
          "新增关键词前务必用 scripts/test_jike_live.py 验证：检查帖子数量、时效性、内容是否与产品机会相关",
          "话题模式（topic feed）已不推荐 — 实测「创业者的日常」返回 0 帖，「产品经理的日常」被新闻机器人霸占",
        ],
      },
    ],
    sourceNotes: {
      // Core tier — high signal
      "search:难用": { signalRate: "~100%", quality: "high", coverage: "7天", notes: "工具痛点直击，帖子精准但数量少（~2帖/周）" },
      "search:有没有工具": { signalRate: "~50%", quality: "high", coverage: "7天", notes: "需求表达型，AI工具/工作流讨论多" },
      "search:效率工具": { signalRate: "~40%", quality: "high", coverage: "7天", notes: "生产力工具需求，含知识管理、AI应用场景" },
      "search:愿意付费": { signalRate: "~100%", quality: "high", coverage: "7天", notes: "付费意愿信号强，但帖子量少（~2帖/周）" },
      "search:AI工具": { signalRate: "~30%", quality: "medium", coverage: "7天", notes: "AI 生态讨论，国内外工具对比、OpenClaw 体验" },
      "search:独立开发": { signalRate: "~50%", quality: "high", coverage: "7天", notes: "独立开发者产品发布、竞品事件、创业经验" },
      // Extended tier — medium signal
      "search:不好用": { signalRate: "~50%", quality: "medium", coverage: "7天", notes: "痛点补充，但含部分家居/生活类吐槽" },
      "search:AI工作流": { signalRate: "~30%", quality: "medium", coverage: "7天", notes: "AI 使用场景和工作流搭建，部分 meta 讨论" },
      "search:踩坑": { signalRate: "~50%", quality: "medium", coverage: "7天", notes: "技术踩坑经验，含 OpenClaw/AI 工具实践" },
      "search:一人公司": { signalRate: "~20%", quality: "medium", coverage: "7天", notes: "最大产出源（~10帖/周），含商业分析和心态分享混合" },
    },
  },
};
