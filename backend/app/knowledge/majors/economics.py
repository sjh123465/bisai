"""经济学专业知识数据 — 微观供求、消费者与厂商、市场结构、宏观政策与增长。"""
ID = "econ"
NAME = "经济学"

# 节点定义：(node_id, name, category, description)
NODES = [
    # ========== 章节 ==========
    ("econ_intro", "经济学导论", "chapter", "经济学研究稀缺资源如何配置：微观关注个体决策与市场机制，宏观关注国民收入、就业与物价的整体水平。"),
    ("micro_intro", "微观经济学基础", "chapter", "以单个消费者、厂商和市场为对象，研究价格如何引导资源配置，核心工具是供求分析与边际分析。"),
    ("supply_demand_intro", "供求与弹性", "chapter", "需求与供给共同决定市场均衡价格与数量，弹性衡量数量对价格等变量变化的敏感程度。"),
    ("consumer_intro", "消费者行为", "chapter", "用效用最大化解释消费选择：预算约束与无差异曲线相切处达到消费者均衡。"),
    ("production_intro", "生产与成本", "chapter", "厂商在技术约束下组织生产，短期受边际报酬递减影响，长期可调整全部要素并形成规模经济。"),
    ("market_structure_intro", "市场结构", "chapter", "按竞争程度分为完全竞争、垄断、垄断竞争与寡头，厂商定价能力依次不同。"),
    ("market_failure_intro", "市场失灵", "chapter", "外部性、公共物品与信息不对称使市场配置偏离效率，需要政府干预或制度设计。"),
    ("macro_intro", "宏观经济学基础", "chapter", "研究国民收入核算、失业、通货膨胀与经济波动，政策目标是充分就业、物价稳定与经济增长。"),
    ("policy_intro", "宏观经济政策", "chapter", "财政政策与货币政策通过总需求影响产出与就业，政策效果受时滞、预期与挤出效应制约。"),
    ("growth_trade_intro", "经济增长与国际贸易", "chapter", "长期增长取决于资本、劳动与技术；比较优势解释了贸易互利的基础。"),

    # ========== 微观基础 ==========
    ("scarcity", "稀缺性", "concept", "资源相对于人的欲望是有限的，稀缺性迫使社会做出选择，是经济学研究的出发点。"),
    ("opportunity_cost", "机会成本", "concept", "为得到某种东西而放弃的其他最佳选择的价值，是衡量决策真实代价的核心概念。"),
    ("marginal_analysis", "边际分析", "concept", "比较增加一单位带来的边际收益与边际成本，边际收益等于边际成本时达到最优。"),
    ("ppf", "生产可能性边界", "concept", "在资源与技术既定条件下，一个经济体所能生产的两种产品的最大组合，边界外不可实现。"),
    ("market_economy", "市场经济", "concept", "由价格机制引导资源配置的经济体制，分散决策通过市场交换实现协调。"),

    # ========== 供求与弹性 ==========
    ("demand", "需求", "concept", "在其他条件不变时，消费者在一定价格下愿意且能够购买的数量；需求曲线通常向右下方倾斜。"),
    ("supply", "供给", "concept", "在其他条件不变时，厂商在一定价格下愿意且能够提供的数量；供给曲线通常向右上方倾斜。"),
    ("equilibrium_price", "均衡价格", "concept", "需求量等于供给量时的价格。价格高于均衡价格出现过剩，低于则出现短缺。"),
    ("demand_elasticity", "需求价格弹性", "concept", "需求量变动百分比与价格变动百分比之比；绝对值大于 1 为富有弹性，降价可增加总收入。"),
    ("supply_elasticity", "供给价格弹性", "concept", "供给量变动百分比与价格变动百分比之比，取决于生产调整的难易与时间长短。"),
    ("consumer_surplus", "消费者剩余", "concept", "消费者愿意支付的最高价格与实际支付价格之差，衡量消费者从交易中获得的福利。"),
    ("producer_surplus", "生产者剩余", "concept", "厂商实际得到的价格与其愿意接受的最低价格之差，衡量生产者的福利。"),
    ("price_control", "价格管制", "concept", "最高限价会导致短缺与排队，最低限价（如最低工资）会导致过剩，通常造成无谓损失。"),

    # ========== 消费者行为 ==========
    ("utility", "效用", "concept", "消费者从消费商品中获得的满足程度，分为基数效用与序数效用两种度量方式。"),
    ("diminishing_marginal_utility", "边际效用递减", "concept", "其他条件不变时，随着消费量增加，每增加一单位带来的效用增量递减，是需求曲线向下倾斜的原因之一。"),
    ("indifference_curve", "无差异曲线", "concept", "给消费者带来相同效用的商品组合轨迹，凸向原点，斜率为边际替代率。"),
    ("budget_constraint", "预算约束", "concept", "消费者支出不超过收入的限制，预算线斜率为两种商品价格之比。"),
    ("consumer_equilibrium", "消费者均衡", "concept", "预算线与无差异曲线相切处，边际替代率等于价格比，消费者实现效用最大化。"),
    ("substitution_effect", "替代效应", "concept", "价格变化使消费者用相对便宜的商品替代较贵商品，导致需求量反向变化。"),
    ("income_effect", "收入效应", "concept", "价格变化改变实际购买力从而影响需求量；正常品与低档品的收入效应方向不同。"),

    # ========== 生产与成本 ==========
    ("production_function", "生产函数", "concept", "描述投入要素与最大产出之间技术关系的函数，如 Q=f(L,K)。"),
    ("diminishing_marginal_product", "边际产量递减", "concept", "其他要素不变时，连续增加一种要素，其边际产量最终递减，是短期生产的基本规律。"),
    ("economies_of_scale", "规模经济", "concept", "产量增加使长期平均成本下降；规模过大则可能出现规模不经济。"),
    ("short_run_cost", "短期成本", "concept", "短期至少有一种要素固定，成本分为固定成本与可变成本，平均成本呈 U 形。"),
    ("long_run_cost", "长期成本", "concept", "长期全部要素可调整，长期平均成本曲线是短期平均成本曲线的包络线。"),
    ("marginal_cost", "边际成本", "concept", "增加一单位产量所增加的总成本；厂商利润最大化的条件是边际收益等于边际成本。"),
    ("average_cost", "平均成本", "concept", "总成本除以产量，包括平均固定成本与平均可变成本；边际成本穿过平均成本最低点。"),

    # ========== 市场结构 ==========
    ("perfect_competition", "完全竞争", "concept", "众多厂商销售同质产品、自由进出、信息完全，厂商是价格接受者，长期经济利润为零。"),
    ("monopoly", "垄断", "concept", "市场只有一个厂商且存在进入壁垒，厂商是价格制定者，按边际收益等于边际成本定价。"),
    ("monopolistic_competition", "垄断竞争", "concept", "产品有差异且厂商众多，短期可获超额利润，长期因进入而趋于零。"),
    ("oligopoly", "寡头", "concept", "少数厂商主导市场，彼此策略相互影响，常用博弈论分析定价与产量决策。"),
    ("price_discrimination", "价格歧视", "concept", "对同一产品向不同消费者收取不同价格，一级、二级、三级价格歧视的获利能力依次降低。"),
    ("game_theory", "博弈论", "concept", "研究策略互动下理性参与者的决策，收益矩阵与合作/非合作博弈是基本分析框架。"),
    ("nash_equilibrium", "纳什均衡", "concept", "给定对方策略不变，任何一方都无法通过单方面改变策略而获益的策略组合，如囚徒困境。"),

    # ========== 市场失灵 ==========
    ("externality", "外部性", "concept", "经济活动对第三方产生未通过价格体现的影响，负外部性导致过度生产，正外部性导致供给不足。"),
    ("public_goods", "公共物品", "concept", "具有非竞争性与非排他性的物品，容易出现搭便车问题，市场供给通常不足。"),
    ("information_asymmetry", "信息不对称", "concept", "交易一方掌握的信息多于另一方，会引发逆向选择与道德风险，降低市场效率。"),
    ("adverse_selection", "逆向选择", "concept", "信息劣势方无法区分质量，导致劣质品挤出优质品，如二手车市场的“柠檬问题”。"),
    ("moral_hazard", "道德风险", "concept", "交易后一方因行为难以被观察而采取损害对方利益的行为，如投保后降低防范。"),
    ("coase_theorem", "科斯定理", "concept", "产权明确且交易成本为零时，当事人可通过谈判内部化外部性，与初始产权归属无关。"),

    # ========== 宏观基础 ==========
    ("gdp", "国内生产总值", "concept", "一定时期内一国境内生产的最终产品与服务的市场价值总和，是衡量经济规模的核心指标。"),
    ("gnp", "国民生产总值", "concept", "一国国民在一定时期内生产的最终产品与服务价值，按国民原则而非地域原则核算。"),
    ("real_nominal_gdp", "名义与实际 GDP", "concept", "名义 GDP 按当期价格计算，实际 GDP 按不变价格计算，两者之比即 GDP 平减指数。"),
    ("cpi", "消费者价格指数", "concept", "按固定篮子商品计算的价格总水平变动，是衡量通货膨胀的常用指标。"),
    ("inflation", "通货膨胀", "concept", "一般价格水平持续上涨，按成因分为需求拉动型与成本推动型，会削弱货币购买力。"),
    ("unemployment", "失业", "concept", "有劳动能力且愿意工作但未找到工作的状态，分为摩擦性、结构性与周期性失业。"),
    ("natural_unemployment", "自然失业率", "concept", "经济处于潜在产出水平时的失业率，由摩擦性与结构性因素决定，无法通过总需求政策消除。"),
    ("phillips_curve", "菲利普斯曲线", "concept", "短期内通货膨胀率与失业率呈反向关系；长期在自然失业率处垂直，不存在稳定的取舍。"),

    # ========== 总需求与乘数 ==========
    ("consumption_function", "消费函数", "concept", "消费随可支配收入增加而增加，C=a+bY，b 为边际消费倾向，介于 0 与 1 之间。"),
    ("multiplier_effect", "乘数效应", "concept", "自发支出增加引起国民收入成倍增加，简单支出乘数为 1/(1-边际消费倾向)。"),
    ("is_lm", "IS-LM 模型", "concept", "IS 曲线表示产品市场均衡，LM 曲线表示货币市场均衡，交点决定均衡利率与产出。"),
    ("aggregate_demand", "总需求", "concept", "价格水平与总需求量之间的关系，向右下方倾斜，受消费、投资、政府支出与净出口影响。"),
    ("aggregate_supply", "总供给", "concept", "价格水平与总产出之间的关系；短期向上倾斜，长期在潜在产出处垂直。"),
    ("stagflation", "滞胀", "concept", "经济停滞与通货膨胀并存，通常由供给冲击引起，使总供给曲线左移。"),

    # ========== 货币与政策 ==========
    ("money", "货币", "concept", "充当交易媒介、价值尺度与贮藏手段的特殊商品或符号，具有 M0、M1、M2 等层次。"),
    ("central_bank", "中央银行", "concept", "负责发行货币、制定货币政策、维护金融稳定的机构，如中国人民银行。"),
    ("reserve_requirement", "存款准备金率", "concept", "商业银行按规定向央行缴存的准备金占存款的比例，提高该比率会收缩货币供给。"),
    ("money_multiplier", "货币乘数", "concept", "基础货币变动引起货币供给量变动的倍数，等于 1/法定准备金率（简化情形）。"),
    ("interest_rate", "利率", "concept", "资金使用的价格，连接现在与未来的消费，也是货币政策的重要中介目标。"),
    ("monetary_policy", "货币政策", "concept", "央行通过公开市场操作、准备金率与利率工具调节货币供给，进而影响总需求。"),
    ("fiscal_policy", "财政政策", "concept", "政府通过支出与税收调节总需求；扩张性财政政策在衰退时刺激经济。"),
    ("crowding_out", "挤出效应", "concept", "政府支出增加推高利率，减少私人投资，从而部分抵消扩张性财政政策的效果。"),

    # ========== 增长与贸易 ==========
    ("economic_growth", "经济增长", "concept", "一国实际产出的长期增加，通常用实际 GDP 增长率衡量，源泉是要素投入与技术进步的积累。"),
    ("solow_model", "索洛模型", "concept", "以资本积累、人口增长与技术进步解释长期增长，资本边际报酬递减使经济收敛于稳态。"),
    ("comparative_advantage", "比较优势", "concept", "各国应专业化生产机会成本较低的产品并参与贸易，即使一方绝对效率都更高也能互利。"),
    ("trade_surplus", "贸易顺差", "concept", "出口额大于进口额，形成贸易顺差；持续顺差会增加外汇储备并可能引发贸易摩擦。"),
    ("exchange_rate", "汇率", "concept", "一种货币兑换另一种货币的比率，分为固定汇率与浮动汇率，影响进出口与资本流动。"),
]


# 关系定义：(source_id, target_id, relation_type)
EDGES = [
    # 章节 → 子节点
    ("econ_intro", "micro_intro", "includes"),
    ("econ_intro", "macro_intro", "includes"),

    ("micro_intro", "scarcity", "includes"),
    ("micro_intro", "opportunity_cost", "includes"),
    ("micro_intro", "marginal_analysis", "includes"),
    ("micro_intro", "ppf", "includes"),
    ("micro_intro", "market_economy", "includes"),

    ("supply_demand_intro", "demand", "includes"),
    ("supply_demand_intro", "supply", "includes"),
    ("supply_demand_intro", "equilibrium_price", "includes"),
    ("supply_demand_intro", "demand_elasticity", "includes"),

    ("consumer_intro", "utility", "includes"),
    ("consumer_intro", "indifference_curve", "includes"),
    ("consumer_intro", "budget_constraint", "includes"),

    ("production_intro", "production_function", "includes"),
    ("production_intro", "short_run_cost", "includes"),
    ("production_intro", "marginal_cost", "includes"),

    ("market_structure_intro", "perfect_competition", "includes"),
    ("market_structure_intro", "monopoly", "includes"),
    ("market_structure_intro", "oligopoly", "includes"),

    ("market_failure_intro", "externality", "includes"),
    ("market_failure_intro", "public_goods", "includes"),
    ("market_failure_intro", "information_asymmetry", "includes"),

    ("macro_intro", "gdp", "includes"),
    ("macro_intro", "inflation", "includes"),
    ("macro_intro", "unemployment", "includes"),
    ("macro_intro", "aggregate_demand", "includes"),

    ("policy_intro", "monetary_policy", "includes"),
    ("policy_intro", "fiscal_policy", "includes"),

    ("growth_trade_intro", "economic_growth", "includes"),
    ("growth_trade_intro", "comparative_advantage", "includes"),
    ("growth_trade_intro", "exchange_rate", "includes"),

    # 微观逻辑链
    ("scarcity", "opportunity_cost", "prerequisite"),
    ("opportunity_cost", "ppf", "prerequisite"),
    ("ppf", "comparative_advantage", "prerequisite"),
    ("marginal_analysis", "consumer_equilibrium", "prerequisite"),
    ("marginal_analysis", "marginal_cost", "prerequisite"),

    ("demand", "equilibrium_price", "prerequisite"),
    ("supply", "equilibrium_price", "prerequisite"),
    ("demand", "demand_elasticity", "prerequisite"),
    ("supply", "supply_elasticity", "prerequisite"),
    ("equilibrium_price", "consumer_surplus", "prerequisite"),
    ("equilibrium_price", "producer_surplus", "prerequisite"),
    ("consumer_surplus", "price_control", "prerequisite"),
    ("demand_elasticity", "price_discrimination", "prerequisite"),

    ("utility", "diminishing_marginal_utility", "prerequisite"),
    ("utility", "indifference_curve", "prerequisite"),
    ("indifference_curve", "budget_constraint", "prerequisite"),
    ("budget_constraint", "consumer_equilibrium", "prerequisite"),
    ("consumer_equilibrium", "substitution_effect", "prerequisite"),
    ("consumer_equilibrium", "income_effect", "prerequisite"),

    ("production_function", "diminishing_marginal_product", "prerequisite"),
    ("production_function", "economies_of_scale", "prerequisite"),
    ("diminishing_marginal_product", "short_run_cost", "prerequisite"),
    ("short_run_cost", "long_run_cost", "extends"),
    ("short_run_cost", "average_cost", "prerequisite"),
    ("average_cost", "marginal_cost", "prerequisite"),

    ("perfect_competition", "monopoly", "similar"),
    ("monopoly", "monopolistic_competition", "similar"),
    ("oligopoly", "game_theory", "prerequisite"),
    ("game_theory", "nash_equilibrium", "prerequisite"),
    ("monopoly", "price_discrimination", "prerequisite"),

    ("externality", "public_goods", "similar"),
    ("information_asymmetry", "adverse_selection", "prerequisite"),
    ("information_asymmetry", "moral_hazard", "prerequisite"),
    ("externality", "coase_theorem", "prerequisite"),

    # 宏观逻辑链
    ("gdp", "gnp", "similar"),
    ("gdp", "real_nominal_gdp", "prerequisite"),
    ("gdp", "consumption_function", "prerequisite"),
    ("consumption_function", "multiplier_effect", "prerequisite"),
    ("multiplier_effect", "fiscal_policy", "prerequisite"),
    ("cpi", "inflation", "prerequisite"),
    ("unemployment", "natural_unemployment", "prerequisite"),
    ("inflation", "phillips_curve", "prerequisite"),
    ("unemployment", "phillips_curve", "prerequisite"),
    ("aggregate_demand", "aggregate_supply", "prerequisite"),
    ("aggregate_supply", "stagflation", "prerequisite"),
    ("aggregate_demand", "is_lm", "extends"),

    ("money", "central_bank", "prerequisite"),
    ("central_bank", "reserve_requirement", "prerequisite"),
    ("reserve_requirement", "money_multiplier", "prerequisite"),
    ("money", "interest_rate", "prerequisite"),
    ("central_bank", "monetary_policy", "prerequisite"),
    ("monetary_policy", "interest_rate", "prerequisite"),
    ("fiscal_policy", "crowding_out", "prerequisite"),
    ("is_lm", "crowding_out", "prerequisite"),

    ("economic_growth", "solow_model", "prerequisite"),
    ("comparative_advantage", "trade_surplus", "prerequisite"),
    ("exchange_rate", "trade_surplus", "prerequisite"),
]


VECTOR_DOCS = [
    {
        "id": "econ_supply_demand_1",
        "text": (
            "需求曲线向右下方倾斜，供给曲线向右上方倾斜，二者交点决定均衡价格与均衡数量。"
            "价格高于均衡价格时出现过剩，厂商降价；低于均衡价格时出现短缺，价格上升。"
            "需求价格弹性等于需求量变动百分比除以价格变动百分比：富有弹性时降价使总收入增加，"
            "缺乏弹性时提价才能增加收入。"
        ),
        "metadata": {"source": "微观经济学教材第2章", "chapter": "demand_elasticity", "page": 36},
    },
    {
        "id": "econ_consumer_1",
        "text": (
            "消费者在预算约束下追求效用最大化。预算线与无差异曲线相切时达到消费者均衡，"
            "此时边际替代率等于两种商品的价格之比。价格变化可分解为替代效应与收入效应："
            "替代效应使消费者转向相对便宜的商品，收入效应通过实际购买力变化影响需求。"
        ),
        "metadata": {"source": "微观经济学教材第3章", "chapter": "consumer_equilibrium", "page": 62},
    },
    {
        "id": "econ_cost_1",
        "text": (
            "短期生产中至少一种要素固定，边际产量最终递减，因此短期边际成本随产量增加而上升。"
            "平均总成本呈 U 形，边际成本曲线从下方穿过平均总成本的最低点。"
            "长期中全部要素可调整，长期平均成本曲线是短期平均成本曲线的包络线，"
            "产量增加带来规模经济时曲线下降。"
        ),
        "metadata": {"source": "微观经济学教材第5章", "chapter": "average_cost", "page": 118},
    },
    {
        "id": "econ_market_1",
        "text": (
            "完全竞争厂商是价格接受者，利润最大化条件是边际收益等于边际成本，长期经济利润为零。"
            "垄断厂商面对向下倾斜的需求曲线，边际收益低于价格，按 MR=MC 定价并获得超额利润。"
            "寡头市场中厂商策略相互影响，纳什均衡表示任何一方都无法单方面改变策略而获益。"
        ),
        "metadata": {"source": "微观经济学教材第7章", "chapter": "monopoly", "page": 168},
    },
    {
        "id": "econ_externality_1",
        "text": (
            "外部性是经济活动对第三方产生但未通过市场价格体现的影响。负外部性使私人成本低于社会成本，"
            "导致过度生产；正外部性使私人收益低于社会收益，导致供给不足。"
            "庇古税、补贴与排污权交易可以内部化外部性；科斯定理指出产权明确且交易成本为零时，"
            "当事人可通过谈判解决外部性问题。"
        ),
        "metadata": {"source": "微观经济学教材第10章", "chapter": "externality", "page": 232},
    },
    {
        "id": "econ_gdp_1",
        "text": (
            "GDP 是一定时期内一国境内生产的最终产品与服务的市场价值总和，按支出法可分解为"
            "消费、投资、政府购买与净出口。名义 GDP 按当期价格计算，实际 GDP 按不变价格计算，"
            "GDP 平减指数等于名义 GDP 与实际 GDP 之比。CPI 按固定篮子计算，是衡量通货膨胀的常用指标。"
        ),
        "metadata": {"source": "宏观经济学教材第2章", "chapter": "gdp", "page": 30},
    },
    {
        "id": "econ_multiplier_1",
        "text": (
            "消费函数 C=a+bY，边际消费倾向 b 介于 0 与 1 之间。自发支出增加会通过连锁消费引起"
            "国民收入成倍增加，简单支出乘数为 1/(1-b)。政府支出乘数与之类似，"
            "但在 IS-LM 框架中，政府支出推高利率会挤出部分私人投资，使实际乘数变小。"
        ),
        "metadata": {"source": "宏观经济学教材第4章", "chapter": "multiplier_effect", "page": 88},
    },
    {
        "id": "econ_monetary_1",
        "text": (
            "中央银行通过公开市场操作、调整存款准备金率和政策利率调节货币供给与利率。"
            "降低准备金率会提高货币乘数，扩张货币供给。扩张性货币政策降低利率、刺激投资与消费，"
            "但可能推高通货膨胀。菲利普斯曲线表明短期内通胀与失业存在替代关系，"
            "长期则回到自然失业率，不存在稳定的取舍。"
        ),
        "metadata": {"source": "宏观经济学教材第8章", "chapter": "monetary_policy", "page": 186},
    },
    {
        "id": "econ_growth_1",
        "text": (
            "经济增长的源泉包括资本积累、劳动投入增加与技术进步。索洛模型表明资本边际报酬递减，"
            "仅靠资本积累无法实现长期人均增长，长期增长最终依赖技术进步。"
            "比较优势说明各国应专业化生产机会成本较低的产品并参与贸易，即使一方在所有产品上"
            "绝对效率更高，双方仍可从贸易中获益。"
        ),
        "metadata": {"source": "宏观经济学教材第12章", "chapter": "solow_model", "page": 268},
    },
    {
        "id": "econ_game_1",
        "text": (
            "博弈论研究策略互动下理性参与者的决策。收益矩阵描述每种策略组合下双方的收益。"
            "纳什均衡是给定对方策略不变时任何一方都无法单方面改进的策略组合；"
            "囚徒困境说明个体理性选择可能导致集体次优结果，价格战与军备竞赛都是典型例子。"
        ),
        "metadata": {"source": "微观经济学教材第8章", "chapter": "nash_equilibrium", "page": 196},
    },
]


ALIASES = {
    "scarcity": ["资源稀缺"],
    "opportunity_cost": ["机会成本概念"],
    "marginal_analysis": ["边际分析", "边际收益等于边际成本"],
    "ppf": ["生产可能性曲线", "PPF"],
    "demand": ["需求曲线"],
    "supply": ["供给曲线"],
    "equilibrium_price": ["市场均衡", "均衡数量"],
    "demand_elasticity": ["需求弹性", "价格弹性"],
    "supply_elasticity": ["供给弹性"],
    "consumer_surplus": ["消费者剩余"],
    "producer_surplus": ["生产者剩余"],
    "price_control": ["最高限价", "最低限价"],
    "utility": ["效用函数"],
    "diminishing_marginal_utility": ["边际效用递减规律"],
    "indifference_curve": ["无差异曲线", "边际替代率"],
    "budget_constraint": ["预算线"],
    "consumer_equilibrium": ["效用最大化"],
    "production_function": ["生产函数"],
    "diminishing_marginal_product": ["边际报酬递减"],
    "economies_of_scale": ["规模经济", "规模不经济"],
    "marginal_cost": ["边际成本", "MC"],
    "average_cost": ["平均成本", "ATC"],
    "perfect_competition": ["完全竞争市场"],
    "monopoly": ["垄断市场", "价格制定者"],
    "monopolistic_competition": ["垄断竞争市场"],
    "oligopoly": ["寡头市场"],
    "price_discrimination": ["价格歧视"],
    "game_theory": ["博弈"],
    "nash_equilibrium": ["纳什均衡", "囚徒困境"],
    "externality": ["外部性", "负外部性", "正外部性"],
    "public_goods": ["公共物品", "搭便车"],
    "information_asymmetry": ["信息不对称"],
    "adverse_selection": ["逆向选择", "柠檬市场"],
    "moral_hazard": ["道德风险"],
    "coase_theorem": ["科斯定理"],
    "gdp": ["国内生产总值", "GDP"],
    "gnp": ["国民生产总值", "GNP"],
    "real_nominal_gdp": ["实际GDP", "名义GDP", "GDP平减指数"],
    "cpi": ["消费者物价指数", "CPI"],
    "inflation": ["通货膨胀", "通胀"],
    "unemployment": ["失业率"],
    "natural_unemployment": ["自然失业率"],
    "phillips_curve": ["菲利普斯曲线"],
    "consumption_function": ["消费函数", "边际消费倾向"],
    "multiplier_effect": ["乘数效应", "支出乘数"],
    "is_lm": ["IS-LM"],
    "aggregate_demand": ["总需求曲线", "AD"],
    "aggregate_supply": ["总供给曲线", "AS"],
    "stagflation": ["滞胀"],
    "central_bank": ["央行", "中央银行"],
    "reserve_requirement": ["存款准备金率"],
    "money_multiplier": ["货币乘数"],
    "interest_rate": ["利率"],
    "monetary_policy": ["货币政策"],
    "fiscal_policy": ["财政政策"],
    "crowding_out": ["挤出效应"],
    "economic_growth": ["经济增长"],
    "solow_model": ["索洛模型", "索洛增长模型"],
    "comparative_advantage": ["比较优势", "绝对优势"],
    "trade_surplus": ["贸易顺差", "贸易逆差"],
    "exchange_rate": ["汇率"],
}
