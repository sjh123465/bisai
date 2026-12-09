"""大学物理专业知识数据 — 力学、振动波动、热学、电磁学、光学与近代物理。"""
ID = "physics"
NAME = "大学物理"

# 节点定义：(node_id, name, category, description)
NODES = [
    # ========== 章节 ==========
    ("mech_intro", "力学", "chapter", "研究物体的机械运动，包括运动学描述、牛顿动力学、动量与能量守恒以及刚体转动。"),
    ("oscillation_intro", "振动与波动", "chapter", "简谐振动是周期性运动的基本模型；振动在介质中传播形成波，干涉、衍射与多普勒效应是波动的基本现象。"),
    ("thermo_intro", "热学", "chapter", "从分子动理论出发研究气体的宏观性质，热力学第一、第二定律给出能量转化与过程方向性的规律。"),
    ("electrostatics_intro", "静电场", "chapter", "研究静止电荷产生的电场，核心是库仑定律、高斯定理与电势，以及电容与电介质。"),
    ("magnetism_intro", "恒定磁场", "chapter", "研究恒定电流产生的磁场，毕奥-萨伐尔定律与安培环路定理是计算磁场的基本工具。"),
    ("induction_intro", "电磁感应与电磁场", "chapter", "磁通量变化产生感应电动势，麦克斯韦方程组统一描述电场与磁场，并预言电磁波。"),
    ("optics_intro", "波动光学", "chapter", "以光的波动性研究干涉、衍射与偏振现象，是光的干涉仪、光栅与偏振器件的基础。"),
    ("modern_intro", "近代物理", "chapter", "从黑体辐射、光电效应到量子力学，研究微观粒子的波粒二象性与量子态。"),

    # ========== 力学 ==========
    ("position_vector", "位置矢量", "concept", "用从坐标原点指向质点位置的矢量 r 描述质点位置，其分量随坐标系选择而变。"),
    ("velocity_acceleration", "速度与加速度", "concept", "速度 v=dr/dt 描述位置变化率，加速度 a=dv/dt=d²r/dt² 描述速度变化率，均为矢量。"),
    ("projectile", "抛体运动", "concept", "忽略空气阻力时，抛体运动可分解为水平匀速与竖直匀变速两个独立分运动。"),
    ("circular_motion", "圆周运动", "concept", "质点在圆周上运动，线速度 v=ωr，向心加速度 a=v²/r=ω²r，方向指向圆心。"),
    ("newton_laws", "牛顿运动定律", "concept", "惯性定律、F=ma 与作用反作用定律构成经典力学基础，适用于惯性参考系。"),
    ("momentum_theorem", "动量定理", "concept", "合外力的冲量等于动量的增量：∫F dt = Δp，是分析碰撞与打击问题的基本工具。"),
    ("momentum_conservation", "动量守恒定律", "concept", "系统所受合外力为零时总动量保持不变；内力远大于外力时也可近似使用。"),
    ("work_energy", "功与动能", "concept", "力对质点做的功 W=∫F·dr；动能 Ek=mv²/2，功是能量转化的量度。"),
    ("kinetic_energy_theorem", "动能定理", "concept", "合外力对质点做的功等于质点动能的增量：W=Ek₂-Ek₁。"),
    ("mechanical_energy_conservation", "机械能守恒定律", "concept", "只有保守力做功时，系统的动能与势能之和保持不变。"),
    ("angular_momentum", "角动量", "concept", "质点对某点的角动量 L=r×p；合外力矩为零时角动量守恒，是开普勒定律与陀螺效应的基础。"),
    ("rigid_body", "刚体定轴转动", "concept", "刚体各点绕固定轴做圆周运动，用角位移、角速度、角加速度描述整体转动。"),
    ("moment_of_inertia", "转动惯量", "concept", "I=Σmᵢrᵢ²，反映刚体转动惯性大小，与质量分布和转轴位置有关，可用平行轴定理换算。"),
    ("torque", "力矩", "concept", "力矩 M=r×F 改变物体的转动状态；定轴转动中 M=Iβ，与牛顿第二定律形式对应。"),

    # ========== 振动与波动 ==========
    ("simple_harmonic", "简谐振动", "concept", "回复力与位移成正比且反向的振动，x=A cos(ωt+φ)，周期 T=2π/ω 由系统本身决定。"),
    ("simple_pendulum", "单摆", "concept", "小角度摆动可近似为简谐振动，周期 T=2π√(l/g)，与摆球质量和振幅无关。"),
    ("damped_oscillation", "阻尼振动", "concept", "存在阻力时振幅随时间衰减，按阻尼强弱分为欠阻尼、临界阻尼与过阻尼。"),
    ("forced_oscillation", "受迫振动与共振", "concept", "周期外力驱动的振动，当驱动力频率接近固有频率时振幅达到最大，称为共振。"),
    ("mechanical_wave", "机械波", "concept", "振动在弹性介质中传播形成机械波，分为横波与纵波，传播的是振动状态与能量而非介质本身。"),
    ("wave_function", "波函数", "concept", "y=A cos[ω(t-x/u)+φ] 描述沿 x 方向传播的简谐波，包含振幅、角频率与波速。"),
    ("wave_superposition", "波的叠加", "concept", "几列波在同一介质中相遇时，各点的位移等于各列波单独引起位移的矢量和。"),
    ("interference", "波的干涉", "concept", "两列频率相同、振动方向相同、相位差恒定的波叠加，形成稳定的加强和减弱分布。"),
    ("standing_wave", "驻波", "concept", "两列振幅相同、传播方向相反的波叠加形成驻波，波节与波腹位置固定。"),
    ("doppler_effect", "多普勒效应", "concept", "波源与观察者相对运动时接收频率发生变化，接近时频率升高，远离时降低。"),

    # ========== 热学 ==========
    ("ideal_gas_law", "理想气体状态方程", "concept", "pV=nRT 或 pV=NkT，描述理想气体压强、体积、温度之间的关系。"),
    ("kinetic_theory", "分子动理论", "concept", "气体压强源于分子对器壁的碰撞，温度是分子平均平动动能的量度：Ek=3kT/2。"),
    ("internal_energy", "内能", "concept", "理想气体内能只是温度的函数，U=(i/2)nRT，i 为自由度。"),
    ("first_law_thermo", "热力学第一定律", "concept", "Q=ΔU+W，系统吸收的热量一部分增加内能，一部分对外做功，是能量守恒的体现。"),
    ("thermodynamic_processes", "等值过程", "concept", "等体、等压、等温与绝热过程各有特定的功、热量与内能变化关系，绝热过程服从 pV^γ=常量。"),
    ("carnot_cycle", "卡诺循环", "concept", "由两个等温过程和两个绝热过程组成的可逆循环，效率 η=1-T₂/T₁，是热机效率的理论上限。"),
    ("heat_engine_efficiency", "热机效率", "concept", "η=W/Q₁=1-Q₂/Q₁，实际热机效率总低于同温区间的卡诺热机。"),
    ("second_law_thermo", "热力学第二定律", "concept", "开尔文表述与克劳修斯表述等价：不可能从单一热源吸热全部转化为功而不产生其他影响。"),
    ("entropy", "熵", "concept", "熵是系统无序度的量度，可逆过程 dS=δQ/T，孤立系统熵不减，给出过程进行的方向。"),

    # ========== 静电场 ==========
    ("coulomb_law", "库仑定律", "concept", "真空中两点电荷间的作用力 F=kq₁q₂/r²，方向沿连线，同种电荷相斥、异种相吸。"),
    ("electric_field", "电场强度", "concept", "E=F/q₀，是描述电场力的性质的矢量；点电荷场强 E=kq/r²，多个场源按矢量叠加。"),
    ("gauss_law", "高斯定理", "concept", "通过任意闭合曲面的电通量等于面内电荷代数和除以 ε₀，对称分布时可用于求场强。"),
    ("electric_potential", "电势", "concept", "电势 V=U/q，是标量；点电荷电势 V=kq/r，场强与电势的关系为 E=-∇V。"),
    ("capacitance", "电容", "concept", "C=Q/U 描述导体储存电荷的能力；平行板电容器 C=εS/d，串联总电容倒数相加。"),
    ("dielectric", "电介质", "concept", "电介质在电场中极化，削弱原场强，使电容增大 εr 倍；击穿场强限制实际耐压。"),

    # ========== 恒定磁场 ==========
    ("biot_savart", "毕奥-萨伐尔定律", "concept", "电流元 Idl 在空间产生的磁感应强度 dB=μ₀I dl×r/(4πr³)，是计算磁场的基本公式。"),
    ("ampere_loop_law", "安培环路定理", "concept", "磁感应强度沿闭合回路的线积分等于 μ₀ 乘以穿过回路的电流代数和，对称电流分布时求磁场很方便。"),
    ("lorentz_force", "洛伦兹力", "concept", "运动电荷在磁场中受力 F=qv×B，方向垂直于速度与磁场，磁场力不做功。"),
    ("ampere_force", "安培力", "concept", "载流导线在磁场中受力 F=∫I dl×B；平行同向电流相互吸引，反向相互排斥。"),
    ("magnetic_flux", "磁通量", "concept", "Φ=∫B·dS 表示穿过曲面的磁感线总数，单位韦伯；磁场是无源场，闭合曲面磁通量为零。"),

    # ========== 电磁感应 ==========
    ("faraday_law", "法拉第电磁感应定律", "concept", "感应电动势 ε=-dΦ/dt，大小与磁通量变化率成正比，负号体现楞次定律。"),
    ("lenz_law", "楞次定律", "concept", "感应电流的磁场总要阻碍引起感应电流的磁通量变化，是能量守恒的体现。"),
    ("motional_emf", "动生电动势", "concept", "导体在磁场中运动产生的电动势 ε=Blv（三者互相垂直时），非静电力为洛伦兹力。"),
    ("induced_emf", "感生电动势", "concept", "磁场随时间变化在空间激发涡旋电场，导体中的感生电动势由涡旋电场提供非静电力。"),
    ("self_inductance", "自感与互感", "concept", "自感电动势 ε=-L dI/dt；互感描述一个线圈电流变化在另一个线圈中引起的电动势。"),
    ("maxwell_equations", "麦克斯韦方程组", "concept", "四个方程统一描述静电场、磁场、变化电场与变化磁场，预言电磁波以光速传播。"),

    # ========== 波动光学 ==========
    ("interference_light", "光的干涉", "concept", "两束相干光叠加产生稳定的明暗条纹，相干条件为频率相同、振动方向相同、相位差恒定。"),
    ("young_double_slit", "杨氏双缝干涉", "concept", "双缝到屏上某点的光程差 δ=d sinθ；δ=kλ 时明纹，δ=(2k+1)λ/2 时暗纹。"),
    ("thin_film_interference", "薄膜干涉", "concept", "薄膜上下表面反射光叠加，需考虑半波损失；用于检验表面平整度与增透膜设计。"),
    ("diffraction", "光的衍射", "concept", "光绕过障碍物在其几何阴影区出现明暗分布，说明光具有波动性，可用惠更斯-菲涅耳原理分析。"),
    ("single_slit_diffraction", "单缝衍射", "concept", "单缝夫琅禾费衍射暗纹条件 a sinθ=kλ，中央明纹最亮最宽，宽度约为其他明纹两倍。"),
    ("diffraction_grating", "衍射光栅", "concept", "光栅方程 d sinθ=kλ，主极大细而亮，用于精确测量波长与光谱分析。"),
    ("polarization", "光的偏振", "concept", "光波电矢量振动方向的不均匀性，横波才有偏振现象；自然光通过偏振片后成为线偏振光。"),
    ("malus_law", "马吕斯定律", "concept", "线偏振光通过检偏器后光强 I=I₀cos²θ，θ 为偏振方向与检偏器透光轴的夹角。"),

    # ========== 近代物理 ==========
    ("blackbody_radiation", "黑体辐射", "concept", "黑体辐射能量按波长分布的实验规律无法用经典理论解释，普朗克提出能量量子化假设解决。"),
    ("photoelectric_effect", "光电效应", "concept", "光照射金属逸出电子，存在截止频率与遏止电压；爱因斯坦用光子说解释：hν=W+Ek。"),
    ("compton_scattering", "康普顿散射", "concept", "X 射线被散射后波长变长，证明光子具有动量 p=h/λ，是光的粒子性的直接证据。"),
    ("bohr_model", "玻尔氢原子模型", "concept", "电子在定态轨道上不辐射，跃迁时吸收或发射光子 hν=E₂-E₁，成功解释氢原子光谱。"),
    ("de_broglie_wave", "德布罗意波", "concept", "实物粒子具有波动性，波长 λ=h/p；电子衍射实验证实了物质波的存在。"),
    ("uncertainty_principle", "不确定关系", "concept", "Δx·Δp ≥ ħ/2，位置与动量不能同时精确确定，反映微观粒子的量子本性。"),
    ("schrodinger_equation", "薛定谔方程", "concept", "描述微观粒子状态随时间演化的基本方程，定态薛定谔方程用于求能量本征值与波函数。"),
    ("hydrogen_atom", "氢原子", "concept", "用量子力学求解氢原子得到量子数 n、l、m 与能级 Eₙ=-13.6 eV/n²，与光谱实验一致。"),
]


# 关系定义：(source_id, target_id, relation_type)
EDGES = [
    # 章节 → 子节点
    ("mech_intro", "position_vector", "includes"),
    ("mech_intro", "velocity_acceleration", "includes"),
    ("mech_intro", "newton_laws", "includes"),
    ("mech_intro", "momentum_theorem", "includes"),
    ("mech_intro", "work_energy", "includes"),
    ("mech_intro", "rigid_body", "includes"),

    ("oscillation_intro", "simple_harmonic", "includes"),
    ("oscillation_intro", "mechanical_wave", "includes"),
    ("oscillation_intro", "interference", "includes"),

    ("thermo_intro", "ideal_gas_law", "includes"),
    ("thermo_intro", "first_law_thermo", "includes"),
    ("thermo_intro", "second_law_thermo", "includes"),
    ("thermo_intro", "entropy", "includes"),

    ("electrostatics_intro", "coulomb_law", "includes"),
    ("electrostatics_intro", "electric_field", "includes"),
    ("electrostatics_intro", "electric_potential", "includes"),
    ("electrostatics_intro", "capacitance", "includes"),

    ("magnetism_intro", "biot_savart", "includes"),
    ("magnetism_intro", "ampere_loop_law", "includes"),
    ("magnetism_intro", "lorentz_force", "includes"),

    ("induction_intro", "faraday_law", "includes"),
    ("induction_intro", "self_inductance", "includes"),
    ("induction_intro", "maxwell_equations", "includes"),

    ("optics_intro", "interference_light", "includes"),
    ("optics_intro", "diffraction", "includes"),
    ("optics_intro", "polarization", "includes"),

    ("modern_intro", "blackbody_radiation", "includes"),
    ("modern_intro", "photoelectric_effect", "includes"),
    ("modern_intro", "de_broglie_wave", "includes"),
    ("modern_intro", "schrodinger_equation", "includes"),

    # 运动学与动力学
    ("position_vector", "velocity_acceleration", "prerequisite"),
    ("velocity_acceleration", "projectile", "extends"),
    ("velocity_acceleration", "circular_motion", "extends"),
    ("velocity_acceleration", "newton_laws", "prerequisite"),
    ("newton_laws", "momentum_theorem", "prerequisite"),
    ("momentum_theorem", "momentum_conservation", "extends"),
    ("newton_laws", "work_energy", "prerequisite"),
    ("work_energy", "kinetic_energy_theorem", "prerequisite"),
    ("kinetic_energy_theorem", "mechanical_energy_conservation", "extends"),
    ("newton_laws", "angular_momentum", "prerequisite"),
    ("circular_motion", "angular_momentum", "prerequisite"),
    ("angular_momentum", "rigid_body", "prerequisite"),
    ("rigid_body", "moment_of_inertia", "prerequisite"),
    ("moment_of_inertia", "torque", "prerequisite"),

    # 振动与波
    ("simple_harmonic", "simple_pendulum", "implemented_by"),
    ("simple_harmonic", "damped_oscillation", "extends"),
    ("damped_oscillation", "forced_oscillation", "extends"),
    ("simple_harmonic", "mechanical_wave", "prerequisite"),
    ("mechanical_wave", "wave_function", "prerequisite"),
    ("wave_function", "wave_superposition", "prerequisite"),
    ("wave_superposition", "interference", "prerequisite"),
    ("interference", "standing_wave", "extends"),
    ("wave_function", "doppler_effect", "prerequisite"),

    # 热学
    ("ideal_gas_law", "kinetic_theory", "prerequisite"),
    ("kinetic_theory", "internal_energy", "prerequisite"),
    ("internal_energy", "first_law_thermo", "prerequisite"),
    ("first_law_thermo", "thermodynamic_processes", "prerequisite"),
    ("thermodynamic_processes", "carnot_cycle", "prerequisite"),
    ("carnot_cycle", "heat_engine_efficiency", "prerequisite"),
    ("first_law_thermo", "second_law_thermo", "prerequisite"),
    ("second_law_thermo", "entropy", "prerequisite"),

    # 电磁学
    ("coulomb_law", "electric_field", "prerequisite"),
    ("electric_field", "gauss_law", "prerequisite"),
    ("electric_field", "electric_potential", "prerequisite"),
    ("electric_potential", "capacitance", "prerequisite"),
    ("capacitance", "dielectric", "extends"),
    ("electric_field", "biot_savart", "similar"),
    ("biot_savart", "ampere_loop_law", "prerequisite"),
    ("electric_field", "lorentz_force", "prerequisite"),
    ("lorentz_force", "ampere_force", "extends"),
    ("ampere_loop_law", "magnetic_flux", "prerequisite"),
    ("magnetic_flux", "faraday_law", "prerequisite"),
    ("faraday_law", "lenz_law", "prerequisite"),
    ("faraday_law", "motional_emf", "includes"),
    ("faraday_law", "induced_emf", "includes"),
    ("motional_emf", "self_inductance", "prerequisite"),
    ("faraday_law", "maxwell_equations", "extends"),
    ("electric_field", "maxwell_equations", "prerequisite"),

    # 光学
    ("interference_light", "young_double_slit", "implemented_by"),
    ("interference_light", "thin_film_interference", "implemented_by"),
    ("diffraction", "single_slit_diffraction", "implemented_by"),
    ("diffraction", "diffraction_grating", "implemented_by"),
    ("polarization", "malus_law", "prerequisite"),
    ("interference", "interference_light", "similar"),

    # 近代物理
    ("blackbody_radiation", "photoelectric_effect", "prerequisite"),
    ("photoelectric_effect", "compton_scattering", "prerequisite"),
    ("photoelectric_effect", "bohr_model", "prerequisite"),
    ("bohr_model", "de_broglie_wave", "prerequisite"),
    ("de_broglie_wave", "uncertainty_principle", "prerequisite"),
    ("uncertainty_principle", "schrodinger_equation", "prerequisite"),
    ("schrodinger_equation", "hydrogen_atom", "implemented_by"),
]


VECTOR_DOCS = [
    {
        "id": "phy_newton_1",
        "text": (
            "牛顿第二定律 F=ma 只在惯性参考系中成立。分析动力学问题的一般步骤："
            "确定研究对象、画受力图、建立坐标系、列牛顿方程、求解并检验。"
            "系统合外力为零时动量守恒；只有保守力做功时机械能守恒。"
            "碰撞问题常用动量守恒，完全弹性碰撞同时满足动能守恒。"
        ),
        "metadata": {"source": "大学物理教材第2章", "chapter": "newton_laws", "page": 42},
    },
    {
        "id": "phy_shm_1",
        "text": (
            "简谐振动满足回复力 F=-kx，运动方程 x=A cos(ωt+φ)，其中 ω=√(k/m)，"
            "周期 T=2π√(m/k) 由系统本身决定。单摆在小角度下周期 T=2π√(l/g)。"
            "振动能量在动能与势能之间转化，总机械能 E=kA²/2 保持不变（无阻尼时）。"
        ),
        "metadata": {"source": "大学物理教材第4章", "chapter": "simple_harmonic", "page": 96},
    },
    {
        "id": "phy_wave_1",
        "text": (
            "简谐波的波函数 y=A cos[ω(t-x/u)+φ]，波长 λ、周期 T、波速 u 满足 u=λ/T。"
            "两列相干波叠加时，空间各点的合振幅由波程差决定："
            "波程差为波长整数倍处加强，为半波长奇数倍处减弱。"
            "驻波由两列反向传播的等幅波叠加形成，相邻波节间距为 λ/2。"
        ),
        "metadata": {"source": "大学物理教材第5章", "chapter": "wave_function", "page": 118},
    },
    {
        "id": "phy_thermo_1",
        "text": (
            "热力学第一定律 Q=ΔU+W 是能量守恒在热现象中的表达，其中 W 为系统对外做功。"
            "理想气体内能只与温度有关 U=(i/2)nRT。等温过程 ΔU=0，绝热过程 Q=0，"
            "等体过程 W=0，等压过程 W=pΔV。卡诺循环效率 η=1-T₂/T₁，是实际热机效率的上限。"
        ),
        "metadata": {"source": "大学物理教材第7章", "chapter": "first_law_thermo", "page": 166},
    },
    {
        "id": "phy_gauss_1",
        "text": (
            "高斯定理：通过任意闭合曲面的电通量等于该曲面所包围电荷的代数和除以 ε₀。"
            "对于球对称、柱对称或面对称的电荷分布，可选择合适的高斯面直接求出场强，"
            "例如均匀带电球壳内部场强为零、外部等效于电荷集中于球心。"
        ),
        "metadata": {"source": "大学物理教材第9章", "chapter": "gauss_law", "page": 214},
    },
    {
        "id": "phy_ampere_1",
        "text": (
            "安培环路定理：磁感应强度沿闭合回路的线积分等于 μ₀ 乘以穿过以该回路为边界的曲面的电流代数和。"
            "长直通电导线磁场 B=μ₀I/(2πr)，长直螺线管内部磁场 B=μ₀nI。"
            "运动电荷受洛伦兹力 F=qv×B，磁场力始终垂直于速度，因此不做功。"
        ),
        "metadata": {"source": "大学物理教材第11章", "chapter": "ampere_loop_law", "page": 258},
    },
    {
        "id": "phy_faraday_1",
        "text": (
            "法拉第电磁感应定律 ε=-dΦ/dt，负号表示感应电动势的方向遵循楞次定律："
            "感应电流的磁场阻碍原磁通量的变化。导体切割磁感线产生动生电动势 ε=Blv；"
            "磁场随时间变化则在空间激发涡旋电场，产生感生电动势。"
        ),
        "metadata": {"source": "大学物理教材第12章", "chapter": "faraday_law", "page": 286},
    },
    {
        "id": "phy_optics_1",
        "text": (
            "杨氏双缝干涉中，双缝间距 d、屏距 D，光程差 δ=dx/D。"
            "δ=kλ 处为明纹，δ=(2k+1)λ/2 处为暗纹，相邻明纹间距 Δx=λD/d。"
            "单缝衍射暗纹条件 a sinθ=kλ，中央明纹宽度约为其他明纹的两倍。"
            "光栅方程 d sinθ=kλ 用于测量波长。"
        ),
        "metadata": {"source": "大学物理教材第14章", "chapter": "young_double_slit", "page": 332},
    },
    {
        "id": "phy_photoelectric_1",
        "text": (
            "光电效应实验规律：存在截止频率 ν₀，低于该频率无论光强多大都不产生光电子；"
            "遏止电压与光强无关而与频率成正比；光电子几乎瞬时逸出。"
            "爱因斯坦光子说给出 hν=W+Ek，其中 W 为逸出功，Ek 为最大初动能。"
            "康普顿散射进一步证明光子具有动量 p=h/λ。"
        ),
        "metadata": {"source": "大学物理教材第16章", "chapter": "photoelectric_effect", "page": 386},
    },
    {
        "id": "phy_uncertainty_1",
        "text": (
            "德布罗意关系 λ=h/p 表明实物粒子具有波动性，电子衍射实验证实了这一点。"
            "不确定关系 Δx·Δp ≥ ħ/2 说明位置与动量不能同时精确确定，这不是测量技术问题，"
            "而是微观粒子的本质属性。定态薛定谔方程用于求束缚态的能量本征值，"
            "氢原子能级 Eₙ=-13.6 eV/n² 与光谱实验吻合。"
        ),
        "metadata": {"source": "大学物理教材第17章", "chapter": "uncertainty_principle", "page": 410},
    },
]


ALIASES = {
    "velocity_acceleration": ["速度和加速度", "运动学"],
    "newton_laws": ["牛顿三定律", "牛顿第二定律", "F=ma"],
    "momentum_conservation": ["动量守恒", "碰撞问题"],
    "mechanical_energy_conservation": ["机械能守恒", "能量守恒"],
    "angular_momentum": ["角动量守恒"],
    "moment_of_inertia": ["转动惯量计算", "平行轴定理"],
    "simple_harmonic": ["简谐运动", "SHM", "弹簧振子"],
    "simple_pendulum": ["单摆周期"],
    "forced_oscillation": ["共振", "共振现象"],
    "mechanical_wave": ["机械波的传播"],
    "interference": ["波的干涉条件", "相干条件"],
    "doppler_effect": ["多普勒"],
    "ideal_gas_law": ["理想气体方程", "pV=nRT"],
    "first_law_thermo": ["热力学第一定律", "Q=ΔU+W"],
    "carnot_cycle": ["卡诺热机"],
    "second_law_thermo": ["热力学第二定律"],
    "entropy": ["熵增原理"],
    "coulomb_law": ["库仑力"],
    "electric_field": ["场强", "电场强度叠加"],
    "gauss_law": ["高斯面"],
    "electric_potential": ["电势差", "电压"],
    "capacitance": ["电容器"],
    "ampere_loop_law": ["安培环路"],
    "lorentz_force": ["洛伦兹力方向"],
    "faraday_law": ["电磁感应定律", "感应电动势"],
    "lenz_law": ["楞次"],
    "self_inductance": ["自感", "互感"],
    "young_double_slit": ["双缝干涉", "杨氏实验"],
    "single_slit_diffraction": ["单缝衍射"],
    "diffraction_grating": ["光栅方程"],
    "polarization": ["偏振光"],
    "malus_law": ["马吕斯"],
    "photoelectric_effect": ["光电效应方程"],
    "de_broglie_wave": ["物质波", "德布罗意关系"],
    "uncertainty_principle": ["测不准原理", "不确定关系"],
    "schrodinger_equation": ["薛定谔"],
}
