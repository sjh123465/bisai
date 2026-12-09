"""高等数学专业知识数据 — 极限、微分、积分、级数与微分方程。"""
ID = "math"
NAME = "高等数学"

# 节点定义：(node_id, name, category, description)
NODES = [
    # ========== 章节 ==========
    ("calc_intro", "高等数学导论", "chapter", "以极限为基本工具研究函数：导数刻画变化率，积分刻画累积量，级数与微分方程处理无限过程。"),
    ("limit_intro", "函数与极限", "chapter", "极限是高等数学的基础，用来描述变量无限接近某个值时的变化趋势，也是连续、导数、积分的定义基础。"),
    ("derivative_intro", "导数与微分", "chapter", "导数描述函数在某点的瞬时变化率，微分描述函数增量的线性主部，二者是微分学的核心。"),
    ("mvt_intro", "微分中值定理与导数应用", "chapter", "中值定理把函数值与导数值联系起来，是证明不等式、研究单调性、极值、凹凸性和泰勒展开的工具。"),
    ("indefinite_intro", "不定积分", "chapter", "不定积分是求导的逆运算，结果是原函数族，是计算定积分与应用问题的基础。"),
    ("definite_intro", "定积分及其应用", "chapter", "定积分是积分和的极限，可表示面积、体积、路程、功等累积量，由牛顿-莱布尼茨公式与不定积分相连。"),
    ("multivariable_intro", "多元函数微分学", "chapter", "研究多元函数的偏导数、全微分、方向导数、梯度与极值，是多元最优化与场论的基础。"),
    ("multiple_integral_intro", "重积分", "chapter", "二重、三重积分把定积分推广到平面和空间区域，用于求体积、质量、重心与通量等。"),
    ("series_intro", "无穷级数", "chapter", "无穷级数研究无穷多项求和的收敛性，幂级数与泰勒级数把函数展开为多项式，是近似计算的重要工具。"),
    ("ode_intro", "常微分方程", "chapter", "常微分方程研究含未知函数及其导数的方程，一阶方程与二阶常系数线性方程是基本类型。"),

    # ========== 函数与极限 ==========
    ("function", "函数", "concept", "设 x 与 y 两个变量，若对 x 的每个取值按某法则有唯一 y 对应，则称 y 是 x 的函数，记作 y=f(x)。"),
    ("elementary_function", "初等函数", "concept", "由幂函数、指数函数、对数函数、三角函数、反三角函数经过有限次四则运算与复合得到，并在定义区间内连续。"),
    ("sequence_limit", "数列极限", "concept", "当 n 无限增大时，数列 {aₙ} 无限接近常数 A，则称 A 为数列极限，记作 lim(n→∞) aₙ = A。"),
    ("function_limit", "函数极限", "concept", "当 x 无限接近 x₀（或无穷）时，f(x) 无限接近 A，则 A 为函数极限；要求去心邻域内有定义。"),
    ("one_sided_limit", "单侧极限", "concept", "左极限 x→x₀⁻ 与右极限 x→x₀⁺；函数极限存在当且仅当左右极限存在且相等。"),
    ("infinitesimal", "无穷小", "concept", "极限为 0 的变量称为无穷小；有限个无穷小的和、积仍为无穷小，有界函数乘无穷小仍为无穷小。"),
    ("limit_rules", "极限运算法则", "concept", "极限的四则运算要求各极限存在；分母极限不为 0 时可直接相除，是计算极限的基本规则。"),
    ("important_limit", "两个重要极限", "concept", "lim(x→0) sin x / x = 1；lim(x→∞) (1+1/x)^x = e，是处理三角与指数型极限的关键。"),
    ("equivalent_infinitesimal", "等价无穷小", "concept",
     "当 x→0 时 sin x ~ x、tan x ~ x、1-cos x ~ x²/2、ln(1+x) ~ x、e^x-1 ~ x，"
     "可在乘除中替换简化极限。"),
    ("squeeze_theorem", "夹逼定理", "concept", "若 g(x) ≤ f(x) ≤ h(x)，且 g、h 的极限都为 A，则 f(x) 的极限也为 A，常用于含振荡或求和的极限。"),
    ("monotone_bounded", "单调有界准则", "concept", "单调递增且有上界（或单调递减且有下界）的数列必有极限，是证明递推数列收敛的常用方法。"),
    ("continuity", "函数连续", "concept", "函数在 x₀ 连续要求在该点有定义、极限存在且极限等于函数值；初等函数在定义区间内连续。"),
    ("discontinuity", "间断点", "concept", "间断点分为第一类（左右极限都存在：可去、跳跃）与第二类（至少一侧极限不存在：无穷、振荡）。"),
    ("zero_point_theorem", "零点定理", "concept", "若 f 在 [a,b] 上连续且 f(a)·f(b) < 0，则存在 ξ∈(a,b) 使 f(ξ)=0，用于证明方程有根。"),
    ("intermediate_value", "介值定理", "concept", "闭区间上连续函数可取到最大值与最小值之间的任意值，零点定理是其特例。"),

    # ========== 导数与微分 ==========
    ("derivative_definition", "导数定义", "concept", "f'(x₀)=lim(Δx→0)[f(x₀+Δx)-f(x₀)]/Δx，表示函数在该点的瞬时变化率，几何上是切线斜率。"),
    ("differentiability_continuity", "可导与连续", "concept", "函数在某点可导则必然连续，但连续不一定可导，例如 y=|x| 在 x=0 处连续但不可导。"),
    ("derivative_rules", "求导法则", "concept", "包括四则运算法则与基本初等函数导数表，是计算一切导数的基础。"),
    ("chain_rule", "链式法则", "concept", "复合函数求导：dy/dx = dy/du · du/dx，即外层导数乘以内层导数，可逐层展开。"),
    ("higher_derivative", "高阶导数", "concept", "对导数再求导得到二阶及更高阶导数；二阶导数用于判断凹凸性与加速度。"),
    ("implicit_differentiation", "隐函数求导", "concept", "由方程 F(x,y)=0 确定 y=y(x) 时，两边对 x 求导并把 y 看作 x 的函数，解出 y'。"),
    ("parametric_derivative", "参数方程求导", "concept", "若 x=x(t)、y=y(t)，则 dy/dx = (dy/dt)/(dx/dt)；二阶导再对 t 求导并除以 dx/dt。"),
    ("differential", "微分", "concept", "dy = f'(x)dx 是函数增量的线性主部；可微与可导等价，可用于近似计算与误差估计。"),
    ("lhopital", "洛必达法则", "concept", "处理 0/0 或 ∞/∞ 型未定式：lim f/g = lim f'/g'，使用前须验证条件并确认极限存在。"),

    # ========== 中值定理与导数应用 ==========
    ("rolle", "罗尔定理", "concept", "f 在 [a,b] 连续、(a,b) 可导且 f(a)=f(b)，则存在 ξ 使 f'(ξ)=0。"),
    ("lagrange_mvt", "拉格朗日中值定理", "concept", "f 在 [a,b] 连续、(a,b) 可导，则存在 ξ 使 f(b)-f(a)=f'(ξ)(b-a)，是微分学的基本定理。"),
    ("cauchy_mvt", "柯西中值定理", "concept", "两个函数满足条件时，[f(b)-f(a)]/[g(b)-g(a)] = f'(ξ)/g'(ξ)，是洛必达法则的理论依据。"),
    ("taylor_formula", "泰勒公式", "concept", "用某点的函数值与各阶导数构造多项式逼近函数，余项可为佩亚诺型或拉格朗日型。"),
    ("monotonicity", "单调性", "concept", "f'(x) > 0 时函数单调递增，f'(x) < 0 时单调递减，判别时需按导数零点划分区间。"),
    ("extremum", "极值", "concept", "极值点处导数可能为 0（驻点）或不存在；可用一阶导数变号或二阶导数符号判别。"),
    ("concavity", "凹凸性", "concept", "f''(x) > 0 时曲线凹（下凸），f''(x) < 0 时凸（上凸）；二阶导变号处为拐点候选。"),
    ("inflection", "拐点", "concept", "曲线凹凸性改变的点，要求二阶导数为 0 或不存在，并且两侧二阶导异号。"),
    ("asymptote", "渐近线", "concept", "包括水平渐近线、铅直渐近线和斜渐近线，由函数在无穷远或间断点附近的行为确定。"),

    # ========== 不定积分 ==========
    ("antiderivative", "原函数", "concept", "若 F'(x)=f(x)，则 F 是 f 的一个原函数；连续函数必有原函数，原函数之间相差常数。"),
    ("basic_integrals", "基本积分公式", "concept", "由基本导数公式反推得到，如 ∫xⁿdx=xⁿ⁺¹/(n+1)+C、∫dx/x=ln|x|+C、∫eˣdx=eˣ+C。"),
    ("substitution_rule", "换元积分法", "concept", "第一类换元（凑微分）与第二类换元（三角代换、根式代换），用于把复杂积分化为基本形式。"),
    ("integration_by_parts", "分部积分法", "concept", "∫u dv = uv - ∫v du，适用于多项式乘指数、对数、三角函数的积分，选 u 时遵循“反对幂指三”的顺序。"),
    ("rational_integral", "有理函数积分", "concept", "通过部分分式分解，把有理函数化为多项式与简单分式之和再逐项积分。"),

    # ========== 定积分 ==========
    ("definite_integral_definition", "定积分定义", "concept", "分割、近似、求和、取极限得到积分和的极限 ∫ₐᵇ f(x)dx，几何意义是曲边梯形面积的代数和。"),
    ("newton_leibniz", "牛顿-莱布尼茨公式", "concept", "若 F 是 f 在 [a,b] 上的原函数，则 ∫ₐᵇ f(x)dx = F(b)-F(a)，把定积分计算转化为求原函数。"),
    ("definite_properties", "定积分性质", "concept", "包括线性性、区间可加性、比较定理、积分中值定理；被积函数为奇函数时对称区间积分为 0。"),
    ("variable_upper_limit", "变上限积分", "concept", "Φ(x)=∫ₐˣ f(t)dt 的导数为 f(x)，是牛顿-莱布尼茨公式的证明基础。"),
    ("improper_integral", "反常积分", "concept", "积分区间无限或被积函数无界时的积分，通过极限定义；收敛性可用比较判别法判断。"),
    ("integral_application", "定积分应用", "concept", "可求平面图形面积、旋转体体积、曲线弧长、变力做功与液体压力等累积量。"),

    # ========== 多元函数微分 ==========
    ("partial_derivative", "偏导数", "concept", "对某一个自变量求导而把其余自变量视为常数，表示函数沿坐标轴方向的变化率。"),
    ("total_differential", "全微分", "concept", "dz = f_x dx + f_y dy 是函数增量的线性主部；偏导数连续时函数可微。"),
    ("multivariable_chain", "多元复合函数求导", "concept", "按链式法则对中间变量逐层求导再相加，画变量关系图可避免漏项。"),
    ("implicit_function_theorem", "隐函数定理", "concept", "F(x,y)=0 在 F_y≠0 的点附近可确定唯一隐函数 y=y(x)，且 y'=-F_x/F_y。"),
    ("directional_derivative", "方向导数", "concept", "函数沿某单位方向 l 的变化率，等于梯度与该方向单位向量的内积。"),
    ("gradient", "梯度", "concept", "grad f=(f_x,f_y)，方向为函数增长最快的方向，模为最大方向导数，垂直于等值线。"),
    ("multivariable_extremum", "多元函数极值", "concept", "先求驻点（各偏导为 0），再用二阶偏导构成的 Hessian 判别极大、极小或鞍点。"),
    ("lagrange_multiplier", "拉格朗日乘数法", "concept", "在约束 g(x,y)=0 下求极值，构造 L=f+λg，令各偏导为 0 解出候选点。"),

    # ========== 重积分 ==========
    ("double_integral", "二重积分", "concept", "二元函数在平面区域上的积分，可化为累次积分计算，用于求体积、质量与平均值。"),
    ("polar_coordinates", "极坐标变换", "concept", "令 x=r cosθ、y=r sinθ，面积元 dxdy = r dr dθ，适合圆形或扇形区域。"),
    ("triple_integral", "三重积分", "concept", "三元函数在空间区域上的积分，可化为累次积分，用于求体积、质量与重心。"),
    ("change_integration_order", "交换积分次序", "concept", "画出积分区域，重新确定内外层积分限；当内层积分难算时常用。"),

    # ========== 无穷级数 ==========
    ("series_convergence", "数项级数", "concept", "无穷多项之和 Σuₙ；部分和数列有极限则级数收敛，否则发散。"),
    ("positive_series_test", "正项级数判别", "concept", "比较判别法、比值判别法、根值判别法与积分判别法，用于判断正项级数敛散性。"),
    ("alternating_series", "交错级数", "concept", "莱布尼茨判别法：项单调递减且趋于 0 时交错级数收敛，余项绝对值不超过首个被舍去的项。"),
    ("absolute_convergence", "绝对收敛", "concept", "若 Σ|uₙ| 收敛则 Σuₙ 绝对收敛；绝对收敛必收敛，条件收敛则不然。"),
    ("power_series", "幂级数", "concept", "形如 Σaₙ(x-x₀)ⁿ 的级数，在收敛区间内可逐项求导与积分，且和函数解析。"),
    ("convergence_radius", "收敛半径", "concept", "由比值或根值极限求得 R，|x-x₀|<R 时绝对收敛，>R 时发散，端点需单独讨论。"),
    ("taylor_series", "泰勒级数", "concept", "函数在 x₀ 处的泰勒级数 Σf⁽ⁿ⁾(x₀)(x-x₀)ⁿ/n!，在收敛域内收敛于函数本身时可展开。"),

    # ========== 常微分方程 ==========
    ("first_order_ode", "一阶微分方程", "concept", "含一阶导数的方程，常见可分离变量、齐次、一阶线性等类型，各有固定解法。"),
    ("separable_equation", "可分离变量方程", "concept", "形如 dy/dx=f(x)g(y)，分离变量后两边积分求解，注意丢失的常数解。"),
    ("linear_first_order", "一阶线性方程", "concept", "y'+P(x)y=Q(x)，通解由积分因子 e^∫Pdx 乘两边得到：y=e^-∫Pdx(∫Q e^∫Pdx dx+C)。"),
    ("second_order_constant", "二阶常系数线性方程", "concept", "y''+py'+qy=f(x)，先求齐次通解，再按 f(x) 形式用待定系数法求特解。"),
    ("characteristic_equation", "特征方程", "concept", "齐次方程对应 r²+pr+q=0，按两个不等实根、重根、共轭复根三种情形写通解。"),
]


# 关系定义：(source_id, target_id, relation_type)
EDGES = [
    # 章节 → 子节点
    ("calc_intro", "limit_intro", "includes"),
    ("calc_intro", "derivative_intro", "includes"),
    ("calc_intro", "indefinite_intro", "includes"),
    ("calc_intro", "definite_intro", "includes"),
    ("calc_intro", "multivariable_intro", "includes"),
    ("calc_intro", "series_intro", "includes"),
    ("calc_intro", "ode_intro", "includes"),

    ("limit_intro", "function", "includes"),
    ("limit_intro", "elementary_function", "includes"),
    ("limit_intro", "sequence_limit", "includes"),
    ("limit_intro", "function_limit", "includes"),
    ("limit_intro", "infinitesimal", "includes"),
    ("limit_intro", "continuity", "includes"),

    ("derivative_intro", "derivative_definition", "includes"),
    ("derivative_intro", "differential", "includes"),

    ("mvt_intro", "rolle", "includes"),
    ("mvt_intro", "lagrange_mvt", "includes"),
    ("mvt_intro", "cauchy_mvt", "includes"),
    ("mvt_intro", "taylor_formula", "includes"),

    ("indefinite_intro", "antiderivative", "includes"),
    ("indefinite_intro", "basic_integrals", "includes"),
    ("indefinite_intro", "substitution_rule", "includes"),
    ("indefinite_intro", "integration_by_parts", "includes"),

    ("definite_intro", "definite_integral_definition", "includes"),
    ("definite_intro", "newton_leibniz", "includes"),
    ("definite_intro", "improper_integral", "includes"),
    ("definite_intro", "integral_application", "includes"),

    ("multivariable_intro", "partial_derivative", "includes"),
    ("multivariable_intro", "total_differential", "includes"),
    ("multivariable_intro", "gradient", "includes"),
    ("multivariable_intro", "multivariable_extremum", "includes"),

    ("multiple_integral_intro", "double_integral", "includes"),
    ("multiple_integral_intro", "triple_integral", "includes"),

    ("series_intro", "series_convergence", "includes"),
    ("series_intro", "power_series", "includes"),

    ("ode_intro", "first_order_ode", "includes"),
    ("ode_intro", "second_order_constant", "includes"),

    # 极限内部
    ("function", "elementary_function", "extends"),
    ("function_limit", "one_sided_limit", "prerequisite"),
    ("function_limit", "infinitesimal", "prerequisite"),
    ("function_limit", "limit_rules", "prerequisite"),
    ("function_limit", "important_limit", "prerequisite"),
    ("function_limit", "squeeze_theorem", "prerequisite"),
    ("sequence_limit", "monotone_bounded", "prerequisite"),
    ("infinitesimal", "equivalent_infinitesimal", "extends"),
    ("function_limit", "continuity", "prerequisite"),
    ("continuity", "discontinuity", "prerequisite"),
    ("continuity", "zero_point_theorem", "extends"),
    ("zero_point_theorem", "intermediate_value", "extends"),

    # 导数内部
    ("derivative_definition", "differentiability_continuity", "prerequisite"),
    ("derivative_definition", "derivative_rules", "prerequisite"),
    ("derivative_rules", "chain_rule", "includes"),
    ("derivative_rules", "higher_derivative", "prerequisite"),
    ("derivative_rules", "implicit_differentiation", "prerequisite"),
    ("derivative_rules", "parametric_derivative", "prerequisite"),
    ("derivative_definition", "differential", "prerequisite"),
    ("derivative_rules", "lhopital", "prerequisite"),

    # 中值定理与应用
    ("rolle", "lagrange_mvt", "extends"),
    ("lagrange_mvt", "cauchy_mvt", "extends"),
    ("lagrange_mvt", "taylor_formula", "prerequisite"),
    ("lagrange_mvt", "monotonicity", "prerequisite"),
    ("monotonicity", "extremum", "prerequisite"),
    ("higher_derivative", "concavity", "prerequisite"),
    ("concavity", "inflection", "prerequisite"),
    ("extremum", "asymptote", "similar"),

    # 积分
    ("derivative_definition", "antiderivative", "prerequisite"),
    ("antiderivative", "basic_integrals", "prerequisite"),
    ("basic_integrals", "substitution_rule", "prerequisite"),
    ("basic_integrals", "integration_by_parts", "prerequisite"),
    ("substitution_rule", "rational_integral", "prerequisite"),
    ("antiderivative", "newton_leibniz", "prerequisite"),
    ("definite_integral_definition", "newton_leibniz", "prerequisite"),
    ("newton_leibniz", "definite_properties", "prerequisite"),
    ("newton_leibniz", "variable_upper_limit", "prerequisite"),
    ("definite_properties", "integral_application", "prerequisite"),
    ("definite_integral_definition", "improper_integral", "extends"),
    ("double_integral", "integral_application", "similar"),

    # 多元与重积分
    ("derivative_definition", "partial_derivative", "prerequisite"),
    ("partial_derivative", "total_differential", "prerequisite"),
    ("partial_derivative", "multivariable_chain", "prerequisite"),
    ("total_differential", "implicit_function_theorem", "prerequisite"),
    ("gradient", "directional_derivative", "prerequisite"),
    ("multivariable_extremum", "lagrange_multiplier", "extends"),
    ("double_integral", "polar_coordinates", "prerequisite"),
    ("double_integral", "change_integration_order", "prerequisite"),
    ("double_integral", "triple_integral", "extends"),

    # 级数与微分方程
    ("series_convergence", "positive_series_test", "prerequisite"),
    ("series_convergence", "alternating_series", "prerequisite"),
    ("series_convergence", "absolute_convergence", "prerequisite"),
    ("power_series", "convergence_radius", "prerequisite"),
    ("power_series", "taylor_series", "prerequisite"),
    ("taylor_formula", "taylor_series", "similar"),
    ("first_order_ode", "separable_equation", "includes"),
    ("first_order_ode", "linear_first_order", "includes"),
    ("second_order_constant", "characteristic_equation", "prerequisite"),
    ("series_convergence", "improper_integral", "similar"),
]


VECTOR_DOCS = [
    {
        "id": "math_limit_1",
        "text": (
            "极限是高等数学的基础。计算极限时先判断类型：连续函数直接代入；0/0 型可因式分解、"
            "有理化或用等价无穷小替换；∞/∞ 型可比较最高次幂或使用洛必达法则。"
            "当 x→0 时，sin x ~ x、tan x ~ x、1-cos x ~ x²/2、ln(1+x) ~ x、e^x-1 ~ x。"
            "等价无穷小只能用于乘除，加减中直接替换可能出错。"
        ),
        "metadata": {"source": "高等数学教材第1章", "chapter": "equivalent_infinitesimal", "page": 24},
    },
    {
        "id": "math_derivative_1",
        "text": (
            "导数是函数增量与自变量增量之比在增量趋于零时的极限，几何意义为切线斜率，"
            "物理意义为瞬时速度。可导必连续，连续不一定可导。"
            "洛必达法则用于 0/0 或 ∞/∞ 型未定式，要求分子分母在去心邻域内可导且分母导数不为零，"
            "并且导数的比值的极限存在；使用后若仍是未定式可重复使用。"
        ),
        "metadata": {"source": "高等数学教材第2章", "chapter": "lhopital", "page": 68},
    },
    {
        "id": "math_mvt_1",
        "text": (
            "拉格朗日中值定理：若 f(x) 在闭区间 [a,b] 上连续、在开区间 (a,b) 内可导，"
            "则存在 ξ∈(a,b)，使 f(b)-f(a)=f'(ξ)(b-a)。"
            "罗尔定理是其 f(a)=f(b) 的特例。柯西中值定理把两个函数的增量之比与导数之比联系起来，"
            "是洛必达法则的理论基础。"
        ),
        "metadata": {"source": "高等数学教材第3章", "chapter": "lagrange_mvt", "page": 92},
    },
    {
        "id": "math_taylor_1",
        "text": (
            "泰勒公式用函数在某点的值和各阶导数构造多项式来逼近函数："
            "f(x)=Σ f⁽ᵏ⁾(x₀)(x-x₀)ᵏ/k! + Rₙ(x)。"
            "佩亚诺余项只说明误差是 (x-x₀)ⁿ 的高阶无穷小，适合求极限；"
            "拉格朗日余项可估计误差大小，适合近似计算。"
        ),
        "metadata": {"source": "高等数学教材第3章", "chapter": "taylor_formula", "page": 110},
    },
    {
        "id": "math_integral_1",
        "text": (
            "牛顿-莱布尼茨公式：若 F'(x)=f(x)，则 ∫ₐᵇ f(x)dx=F(b)-F(a)。"
            "它把定积分的计算转化为求原函数。定积分具有线性性、区间可加性和比较定理；"
            "变上限积分 Φ(x)=∫ₐˣ f(t)dt 的导数为 f(x)。"
            "反常积分通过极限定义，判断敛散性常用比较判别法。"
        ),
        "metadata": {"source": "高等数学教材第5章", "chapter": "newton_leibniz", "page": 176},
    },
    {
        "id": "math_series_1",
        "text": (
            "正项级数的常用判别法：比较判别法（与 p 级数、几何级数比较）、"
            "比值判别法（lim uₙ₊₁/uₙ < 1 收敛，> 1 发散）、根值判别法与积分判别法。"
            "交错级数用莱布尼茨判别法：项单调递减且趋于 0 时收敛。"
            "绝对收敛的级数一定收敛，条件收敛的级数需要单独处理。"
        ),
        "metadata": {"source": "高等数学教材第8章", "chapter": "positive_series_test", "page": 268},
    },
    {
        "id": "math_power_series_1",
        "text": (
            "幂级数 Σaₙ(x-x₀)ⁿ 的收敛半径 R 可由比值判别法求得："
            "R = lim |aₙ/aₙ₊₁|，或 R = 1/lim ⁿ√|aₙ|。"
            "在 |x-x₀|<R 内绝对收敛，在 |x-x₀|>R 时发散，端点 x=x₀±R 需要单独代入判断。"
            "收敛区间内幂级数可逐项求导和逐项积分，收敛半径不变。"
        ),
        "metadata": {"source": "高等数学教材第8章", "chapter": "convergence_radius", "page": 285},
    },
    {
        "id": "math_ode_1",
        "text": (
            "一阶线性微分方程 y'+P(x)y=Q(x) 的通解可用积分因子法求得："
            "两边乘以 e^∫P(x)dx，左边化为 (y e^∫Pdx)'，再积分得到"
            "y=e^-∫Pdx (∫Q(x)e^∫Pdx dx + C)。"
            "可分离变量方程通过分离 x 与 y 后两边积分求解，注意检验丢失的常数解。"
        ),
        "metadata": {"source": "高等数学教材第9章", "chapter": "linear_first_order", "page": 330},
    },
    {
        "id": "math_multiple_integral_1",
        "text": (
            "二重积分在直角坐标下化为累次积分计算，积分次序可交换。"
            "当区域是圆、圆环或扇形时使用极坐标：x=r cosθ，y=r sinθ，面积元 dxdy=r dr dθ。"
            "三重积分可化为三次积分；轴对称或球对称区域分别采用柱坐标、球坐标可显著简化。"
        ),
        "metadata": {"source": "高等数学教材第7章", "chapter": "polar_coordinates", "page": 236},
    },
    {
        "id": "math_lagrange_1",
        "text": (
            "条件极值用拉格朗日乘数法：求 z=f(x,y) 在约束 g(x,y)=0 下的极值，"
            "构造 L(x,y,λ)=f(x,y)+λg(x,y)，令 L 对各变量的偏导数为 0，"
            "解方程组得到候选点，再结合实际背景判断极大或极小。"
            "梯度 grad f=(f_x,f_y) 指向函数增长最快的方向，与等值线垂直。"
        ),
        "metadata": {"source": "高等数学教材第6章", "chapter": "lagrange_multiplier", "page": 210},
    },
]


ALIASES = {
    "limit_intro": ["极限", "求极限"],
    "function_limit": ["函数极限存在", "极限存在的条件"],
    "one_sided_limit": ["左极限", "右极限"],
    "infinitesimal": ["无穷小量"],
    "important_limit": ["重要极限", "sinx/x", "1+1/x的x次方"],
    "equivalent_infinitesimal": ["等价无穷小替换", "等价替换"],
    "squeeze_theorem": ["夹逼准则"],
    "continuity": ["连续函数", "函数连续性"],
    "discontinuity": ["间断点的分类", "可去间断点"],
    "derivative_definition": ["导数的定义", "瞬时变化率"],
    "differentiability_continuity": ["可导与连续的关系"],
    "chain_rule": ["复合函数求导"],
    "lhopital": ["洛必达", "未定式"],
    "lagrange_mvt": ["拉格朗日中值定理", "中值定理"],
    "taylor_formula": ["泰勒展开", "泰勒公式余项"],
    "extremum": ["极值点", "求极值"],
    "concavity": ["凹凸区间", "曲线凹凸性"],
    "substitution_rule": ["换元法", "凑微分"],
    "integration_by_parts": ["分部积分"],
    "newton_leibniz": ["牛顿莱布尼茨公式", "微积分基本公式"],
    "improper_integral": ["广义积分"],
    "partial_derivative": ["偏导"],
    "gradient": ["梯度向量"],
    "multivariable_extremum": ["二元函数极值", "多元极值"],
    "lagrange_multiplier": ["拉格朗日乘子法", "条件极值"],
    "double_integral": ["二重积分的计算"],
    "polar_coordinates": ["极坐标"],
    "positive_series_test": ["比值判别法", "比较判别法"],
    "power_series": ["幂级数展开"],
    "convergence_radius": ["收敛域", "收敛区间"],
    "linear_first_order": ["一阶线性微分方程", "积分因子"],
    "second_order_constant": ["二阶常系数非齐次方程"],
}
