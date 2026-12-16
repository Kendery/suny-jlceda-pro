#!/usr/bin/env python3
"""
SunY JLCEDA Pro — Unified Plain-Language ("人话版") Audit Report Renderer.

Translates raw Schematic / PCB / Manufacturing Package audit JSON into an
easy-to-understand Chinese report with:
  1. Traffic-light one-sentence verdict (红绿灯一句话总评)
  2. 4-step issue cards (发现了什么 / 通俗解释 / 不改会怎样 / 怎么改最省事)
  3. Full plain-language checklist (全项白话体检清单 — explains what passed too!)
  4. Cost-saving & hand-soldering tips (打样省钱 & 焊接装机贴士)
  5. Collapsible / structured technical appendix (附录：原始技术参数明细)

Supports style='friendly' (default) and style='concise' (compact technical view).
Zero external dependencies (Python 3 stdlib only).
"""
import re


SEV_META = {
    'P0': ('🔴 必须先改（致命项）', '不改大概率会不通电、烧芯片、短路，或直接无法发去打样'),
    'P1': ('🟡 建议优化（风险项）', '板子可能能点亮，但存在干扰、通信不稳、开裂或难焊接风险'),
    'P2': ('🟢 省钱/体验提示（优化项）', '不改也能正常工作，改了通常能省打样/贴片费或提升做工'),
}


def explain_finding(raw_text):
    """Map a technical finding string to (short_title, plain_why, consequence, how_to_fix)."""
    s = str(raw_text or '').strip()

    # ---------------- Schematic Topology & BOM ----------------
    if 'single-pin floating net' in s:
        return (
            '有“只接了一端”的悬空网络（飞线/漏连）',
            '原理图里某条连线（网络标号）全图只连到了 1 个引脚，另一端没接任何元件——通常是网络名字拼错了、大小写不一致，或者忘了连过去。',
            '相当于电线剪断了一头悬在半空，对应功能大概率直接失灵，严重时（如使能脚/复位脚）会导致芯片乱动作。',
            '在原理图里全局搜索上面列出的网络名，确认是不是拼写错了；如果真是故意不用的测试点/悬空脚，请改名为 `TP_*` 或放一个“非连接(NC)”叉号标记。',
        )
    if 'decoupling capacitors' in s:
        return (
            '某条芯片供电线路缺少退耦电容',
            '退耦电容就像芯片门口的“小型蓄水池”，芯片开关瞬间需要猛抽电流，靠它就近瞬间补水，顺便把电源上的杂波滤掉。',
            '芯片工作时供电电压会瞬间掉坑，轻则单片机莫名其妙重启、ADC 读数乱跳，重则通信频繁丢包。',
            '在该电源轨上，给每颗 IC 的电源脚就近补一颗 `100nF (0.1uF)` 陶瓷电容到地（越靠近芯片引脚越好）。',
        )
    if 'I2C line' in s and 'no resistor' in s:
        return (
            'I2C 通信线（SCL/SDA）缺少上拉电阻',
            'I2C 总线采用“开漏输出”，就像一扇只能往下拉的弹簧门：芯片只能把信号拉到 0V，必须靠一颗接在电源上的电阻才能把电平弹回高电平。',
            '上电后屏幕、温度传感器或 EEPROM 完全没反应，程序一直卡在 I2C 通信超时。',
            '在 `SCL` 和 `SDA` 两条线上分别接一颗 `4.7kΩ`（高速或线长时用 `2.2kΩ`）电阻到 `3.3V`（若外部模块板载已自带上拉，则可人工确认放行）。',
        )
    if 'USB-C line' in s and '5.1k' in s:
        return (
            'Type-C 接口的 CC 引脚缺少 5.1kΩ 下拉电阻',
            'Type-C 充电头/电脑通过检测 `CC1 / CC2` 对地是不是有 `5.1kΩ` 电阻，来判断“对面插了设备，我要开始送 5V 电了”。',
            '用双头 Type-C 线（C-to-C 充电头或笔记本）插上去完全没电！只有老式 USB-A 转 C 线才能勉强亮。',
            '给 `CC1` 和 `CC2` **各自独立**接一颗 `5.1kΩ (1%)` 电阻到 `GND`（注意两脚不能并在一起共用一颗电阻）。',
        )
    if 'Reset net' in s:
        return (
            '单片机复位脚（NRST）缺少上拉/滤波保护',
            '复位脚非常敏感，只要电平稍微抖一下就会把单片机重启；通常需要靠电容把外界尖峰脉冲吸收掉。',
            '板子旁边继电器吸合、手碰外壳静电或电源轻微波动时，单片机容易莫名其妙自动重启。',
            '在复位脚对地并联一颗 `100nF` 滤波电容（最好再串/并一颗 `10kΩ` 上拉电阻到 `3.3V`）。',
        )
    if 'MCU boot pin' in s:
        return (
            '单片机启动模式脚（BOOT0）处于悬空状态',
            '单片机上电瞬间要读 `BOOT0` 是高还是低，才能决定是“运行你写的程序”还是“进串口下载模式”。',
            '悬空引脚电平会随手摸或环境干扰随机乱跳，导致板子有时候能开机、有时候上电毫无反应。',
            '通过一颗 `10kΩ` 电阻把 `BOOT0` 稳稳拉到 `GND`（需要串口烧录时再加个跳线或按键临时拉高）。',
        )
    if 'MOSFET gate net' in s:
        return (
            'MOS 管栅极（控制脚）缺少限流或下拉电阻',
            'MOS 管的栅极像一个小电容，直接裸连芯片既容易在开关瞬间产生振铃，又容易在单片机还没启动时因悬空误导通。',
            '上电瞬间加热片/电机/制冷片可能猛地误动作一下，高频 PWM 驱动时还容易引起 MOS 管发烫甚至炸管。',
            '在驱动线串一颗 `10Ω~100Ω` 栅极电阻抑制振铃，并在栅极对源极/地之间并一颗 `10kΩ` 下拉电阻确保上电默认关断。',
        )
    if 'Netlist vs BOM mismatch' in s:
        return (
            '原理图网表和 BOM 物料清单里的元件对不上',
            '原理图里的某个元器件没出现在 BOM 里，或者 BOM 里多出了原理图已经删掉的老器件。',
            '发去买料或做 SMT 贴片时，会出现“板子上有焊盘但没买料”或者“多买了一堆无用元件”的尴尬。',
            '在嘉立创 EDA 里重新执行一次“导出 BOM”，并检查是否有器件误勾选了“不加入 BOM（Exclude from BOM）”。',
        )
    if 'missing valid LCSC C-code' in s:
        return (
            'BOM 里有物料缺少立创商城编号（C 开头编码）',
            '立创编号（如 `C1525`）是嘉立创配单和 SMT 贴片的唯一身份证，没有它系统识别不出你要贴哪颗具体料。',
            '提交嘉立创 SMT 或一键配单时会被打回，需要手工逐条去商城搜型号匹配，既耗时又容易选错封装。',
            '在原理图对应器件的属性里补全有效的立创商城 `C` 编号，或直接从立创商城库重新绑定一次器件。',
        )
    if 'duplicate passive' in s:
        return (
            '同阻值/同封装的阻容拆成了多行不同料号（可合并省钱）',
            '比如全板都是 `10kΩ 0603` 电阻，但原理图里混用了两家不同品牌/精度的料号，BOM 就拆成了两行。',
            '发嘉立创 SMT 贴片时，每多出一种扩展库物料就要多收一次换料费（约 15~20 元/种）。',
            '把相同参数且无特殊精度要求的阻容统一替换成同一个立创基础库 `C` 编号，直接省掉多余换料费。',
        )

    # ---------------- Live PCB Deep Diagnostics ----------------
    if 'Native DRC reported' in s:
        return (
            'PCB 原生设计规则检查（DRC）有报错',
            'DRC 是 EDA 软件自带的“交警”，专门查两根线会不会靠太近短路、线有没有断、焊盘有没有撞到边框。',
            '带着 DRC 报错发去制板，做出来的板子极可能直接短路烧电源，或者铜皮断路不通电。',
            '在嘉立创 EDA 中打开左侧“设计规则检查（DRC）”面板，逐条双击定位高亮处并修到 `0` 错误后再导出 Gerber。',
        )
    if 'unrouted ratline' in s:
        return (
            'PCB 上还有没连完的飞线（断路）',
            '飞线代表原理图里要求连在一起的两个引脚，在 PCB 上还没有画铜线把它们真正接通。',
            '打出来的板子对应线路是彻底断开的，只能焊完板后拿漆包线满板飞线补救。',
            '在嘉立创 EDA 里打开飞线显示，按提示把剩余未布通的网络走线或打过孔连上，直到飞线数归零。',
        )
    if 'Schematic/PCB desync' in s:
        return (
            '原理图和 PCB 的元器件数量/位号不同步',
            '你改了原理图（加减了元件或改了位号），但忘了同步更新到 PCB，或者在 PCB 里手动多放/少删了元件。',
            '导出的贴片坐标和物料清单会打架，焊完后可能发现多出来或少了关键电路。',
            '在原理图界面点击顶部菜单“设计 → 更新/转换原理图到 PCB”，核对差异列表并同步一致。',
        )
    if 'track segment(s) < 4mil' in s:
        return (
            '有走线细于 4 mil（0.1 mm），低于经济打样工艺安全线',
            '4 mil 差不多是一根头发丝的宽度；嘉立创标准 4 层经济板安全线宽一般建议 `≥ 5~6 mil`。',
            '不仅可能触发高精密制板加价，蚀刻时还存在细线断线、良率下降的风险。',
            '在 DRC 或走线筛选里找出 `< 4 mil` 的细线，统一加粗到 `≥ 6 mil`（普通信号）或按载流要求加粗。',
        )
    if 'annular ring < 0.10mm' in s:
        return (
            '有过孔的铜环（焊环）太窄（< 0.10 mm）',
            '过孔是上下层联通的“电梯井”，钻头在铜盘中间打孔时总有微小偏移，四周铜环太窄就会被钻头削破。',
            '钻偏后孔壁和走线直接断开，板子会出现极难排查的时通时断（虚连）故障。',
            '把问题过孔的外径调大，建议统一使用嘉立创最稳妥的经济尺寸：`孔径 0.3 mm / 外径 0.6 mm`（铜环 0.15 mm）。',
        )
    if 'preserveSilos=true' in s:
        return (
            '铺铜开启了“保留孤岛（死铜）”',
            '铺铜时缝隙里会切出一些既不接地也不接电源的孤立碎铜片，工程上叫“死铜/孤铜”。',
            '这些碎铜片会像微型天线一样耦合和辐射电磁干扰，拖累模拟采样和通信抗干扰能力。',
            '选中对应铺铜区域，在右侧属性栏取消勾选“保留孤岛（Preserve Silos）”，然后按 `Shift+B` 重建全部铺铜。',
        )
    if 'Inner1 (L2 GND plane) contains' in s:
        return (
            '内层主地平面（第 2 层）被较多走线切割了',
            '4 层板最核心的优势就是留一整张完整干净的第 2 层作为“主参考地”，让所有高速/数字信号就近回流。',
            '地平面被割得七零八落后，信号回流被迫绕大圈，电磁辐射（EMI）和互相串扰会明显变大。',
            '尽量把第 2 层的普通信号线挪回顶层（L1）或底层（L4），保证主地平面完整连续。',
        )
    if 'Copper near board edge' in s:
        return (
            '走线或过孔离板边太近（< 0.45 mm）',
            '板厂最后要用铣刀或 V-Cut 刀沿着板框把你的板子切下来，边缘留白不够容易一刀切到铜皮。',
            '轻则铜皮露在板边氧化生锈、手摸漏电，重则直接把板边走线铣断报废。',
            '把靠板边的走线和过孔往板内挪动，保证铜皮距板框至少 `≥ 0.5 mm`（铺铜内缩 ≥ 0.5 mm）。',
        )
    if 'silkscreen text-on-text overlap' in s:
        return (
            '丝印文字互相重叠压在一起了',
            '两个元件位号或者引脚说明叠在了一块，印到板子上会变成一团白色糊字。',
            '手工焊接、维修或接线时根本看不清哪个是哪个，很容易焊错阻值或插错线。',
            '运行技能自带的一键丝印重排工具（`lceda_runner.py polish-silkscreen --reuse-gui`），或手动错开重叠文字。',
        )
    if 'silkscreen label(s) overlap or sit too close to vias' in s:
        return (
            '丝印文字压在了过孔上',
            '文字印在过孔钻孔或阻焊开窗上时，中间会被洞挖掉一块，字符残缺不全。',
            '比如 `R8` 缺一角变成 `R3`，或者 `C6` 缺口变成 `C5`，手工焊板时极易看错焊错料。',
            '运行一键丝印重排避让全板过孔，或手动把压孔的位号挪开 `≥ 0.2 mm`。',
        )
    if 'stroke width <' in s:
        return (
            '有丝印线条太细，板厂印出来容易糊掉或断笔',
            'PCB 油墨丝印精度不如激光打印纸，线条细于 `5 mil` 时，绿油板上经常印不上或字迹发虚。',
            '到手后元件编号模糊难辨，失去丝印参考价值。',
            '把丝印线宽统一调到 `≥ 5.0~6.0 mil`，推荐用 `Arial` 或清晰矢量字号（阻容 `≥ 28~32 mil`）。',
        )
    if 'Silkscreen designator drift' in s:
        return (
            '部分元件位号离器件本体太远，手工焊接不好辨认',
            '有些位号为了躲避障碍被挤到了几毫米外，看着像旁边别的电阻的编号。',
            '手工拿烙铁焊板时，必须反复切回电脑对照图才能确认对应关系，极易焊错位置。',
            '使用 V3/V4 紧贴器件丝印重排脚本，让每个元件位号紧挨本体边缘（目标中位距离 `< 1.0 mm`）。',
        )
    if 'MLCC capacitor(s) within 3.0mm' in s:
        return (
            '贴片陶瓷电容（MLCC）离板边太近（< 3.0 mm）',
            '贴片陶瓷电容本体是脆性陶瓷做的，如果拼板走 V-Cut 掰板，板边受力弯曲瞬间最容易把它掰出肉眼看不见的微裂纹。',
            '最坑的是刚焊好测试正常，过几天或通大电后裂纹处突然内部短路冒烟起火。',
            '把板边 `3 mm` 内的陶瓷电容往里挪一挪，或者旋转成与板边平行放置以减小弯折应力。',
        )
    if 'exceeds JLCPCB <=100x100mm' in s:
        return (
            '板子尺寸略超 100 × 100 mm，无法享受嘉立创经济打样优惠',
            '嘉立创 2 层 / 4 层板在 `100 × 100 mm` 以内是特价经济档，哪怕多出 `1 mm` 价格也会立刻跳涨。',
            '无谓多花一笔打样费（尤其是 4 层板差价较明显）。',
            '如果外壳结构允许，把板框微调收进 `100 × 100 mm` 以内立省打样费。',
        )
    if 'Bottom Layer' in s or 'Bottom-side part' in s:
        return (
            '底层只放了极少数元件，触发双面贴片加价',
            '只要背面哪怕只多放了 1 颗小电阻，SMT 工厂就必须多做一块钢网、多走一遍贴片机和回流焊炉。',
            '双面 SMT 会直接增加一笔额外的开机/工程费和钢网费，且手工吹焊时背面元件容易掉件。',
            '把这几颗背面器件挪回顶层，实现“全顶层单面贴片”，既省钱又好焊。',
        )
    if 'drill < 0.30mm' in s:
        return (
            '使用了小于 0.3 mm 的微型过孔，可能触发微孔加价',
            '嘉立创经济板免费过孔下限通常是 `0.3 mm` 孔径，小于该值属于精细钻孔工艺。',
            '下单计价时系统会自动加收微孔工艺费。',
            '将过孔统一改为 `0.3 mm 孔径 / 0.6 mm 外径` 即可零加价打样。',
        )

    # ---------------- Offline Manufacturing Package ----------------
    if 'missing Top (.GTL) or Bottom (.GBL)' in s:
        return (
            'Gerber 压缩包里缺少顶层或底层铜皮文件（GTL/GBL）',
            'GTL/GBL 是板厂蚀刻上下两面电路走线的核心图纸，少了就做不出完整电路板。',
            '上传到嘉立创下单系统会直接报错拒单，或者做出来的板子少一面线路。',
            '在嘉立创 EDA 导出 Gerber 时勾选“全部导出”，不要手动取消勾选顶层或底层。',
        )
    if 'missing Board Outline' in s:
        return (
            'Gerber 压缩包里缺少板框外轮廓文件（GKO/GM1）',
            '板框层告诉板厂把这块板子切多大、圆角多少，没有它工厂不知道怎么下刀。',
            '下单系统无法自动识别板子尺寸，会被工程审核打回要求重传。',
            '确认 PCB 上已在“边框层（BoardOutline）”画好闭合外框，并重新导出完整 Gerber。',
        )
    if 'missing NC Drill' in s:
        return (
            'Gerber 压缩包里缺少钻孔文件（DRL）',
            '钻孔文件记录了所有过孔、直插引脚孔和螺丝孔的坐标与孔径。',
            '没有钻孔文件，做出来的板子一个洞都没有，直插元件插不进去，多层板上下也不通。',
            '重新导出 Gerber 时务必同时勾选导出钻孔（Excellon DRL）文件。',
        )
    if '0-byte file' in s:
        return (
            'Gerber 压缩包里存在 0 字节的空文件',
            '某个图层文件虽然导出来了，但里面完全没有内容（大小为 0）。',
            '可能是导出过程被中断或该层漏画了内容，容易导致板厂审核报错。',
            '检查对应的图层是否正常绘制，并重新完整导出一次 Gerber 压缩包。',
        )
    if 'missing Top or Bottom Solder Mask' in s:
        return (
            'Gerber 压缩包里缺少阻焊层文件（GTS/GBS）',
            '阻焊层决定哪里刷绿油绝缘、哪里露铜留焊盘。',
            '缺阻焊层会导致焊盘被绿油盖死焊不上锡，或者板厂审核打回。',
            '重新导出 Gerber 时勾选顶层和底层阻焊层。',
        )
    if 'missing Top Silkscreen' in s:
        return (
            'Gerber 压缩包里缺少顶层丝印层（GTO）',
            '顶层丝印就是板子上印的白色元件编号和接口文字。',
            '做出来的板子光秃秃没有任何标识，手工焊接和接线会非常痛苦。',
            '重新导出 Gerber 时勾选顶层丝印层（TopSilkscreen）。',
        )
    if 'CPL coordinate collision' in s:
        return (
            '贴片坐标文件（CPL）里有两颗元件叠在同一个坐标点上',
            '同一板面上两颗器件的中心点距离小于 `0.25 mm`，贴片机吸嘴会直接把第二颗砸在第一颗上面。',
            'SMT 产线会直接撞件报废，或被工厂 CAM 审核拦下。',
            '回到 PCB 里搜索上面列出的两个位号，检查是不是不小心叠放了重复器件，分开后重新导出 CPL。',
        )
    if 'BOM vs CPL ref diff' in s:
        return (
            'BOM 物料表和 CPL 贴片坐标里的位号不一致',
            '有些位号只在采购单（BOM）里出现，或者只在贴片坐标（CPL）里出现。',
            'SMT 贴片时会出现“有坐标没料贴”或“买了料不知道贴哪”的问题（直插手工焊器件除外）。',
            '核对差异位号：若是机械孔/纯铜焊盘可忽略，若是需要贴片的元件请重新从同一版 PCB 同步导出 BOM 和 CPL。',
        )

    return (
        '检测到潜在工程风险项',
        f'体检引擎标记了以下问题：`{s}`。',
        '若未核实清楚直接投产，可能导致功能异常、返工或额外费用。',
        '请根据上面列出的具体器件或网络名，回到嘉立创 EDA 中定位确认并按需修正。',
    )


def _verdict_banner(score, p0_cnt, p1_cnt, p2_cnt, domain_label):
    if p0_cnt > 0:
        return (
            f'🛑 **先别急着打样！** 本次{domain_label}共查出 **{p0_cnt} 个致命项**'
            f'（另含 {p1_cnt} 个建议优化项、{p2_cnt} 个省钱/体验提示），综合得分 **`{score} / 100`**。'
            f'请优先把下面带 🔴 标记的问题改掉，改完再发板最稳妥。'
        )
    if p1_cnt > 0:
        return (
            f'⚠️ **基本可用，但建议花 5 分钟把隐患顺手改掉**：本次{domain_label}未发现致命短路/断路问题，'
            f'但查出 **{p1_cnt} 个稳定性/焊接风险项**（另含 {p2_cnt} 个优化提示），综合得分 **`{score} / 100`**。'
        )
    if p2_cnt > 0:
        return (
            f'✅ **可以放心推进/打样！** 本次{domain_label}全部核心安全项全部过关（`0` 致命、`0` 风险），'
            f'仅有 **{p2_cnt} 条省钱/体验小建议**，综合得分 **`{score} / 100`**。'
        )
    return (
        f'✅ **完美过关，可以放心发去打样/贴片！** 本次{domain_label}所有核心规则、电气/工艺安全与省钱项全部通过'
        f'（`0` 致命、`0` 风险、`0` 扣分），综合得分 **`{score} / 100`**。'
    )


def _render_issue_cards(findings):
    lines = ['## 二、查出的问题详解（发现 → 原理 → 后果 → 怎么改）', '']
    total = sum(len(findings.get(k, [])) for k in ('P0', 'P1', 'P2'))
    if total == 0:
        lines.append('🎉 **本次体检未发现任何报错、隐患或扣分项！** 你可以直接查看下面的“白话体检清单”，确认每一项我们都帮你查过了。')
        lines.append('')
        return lines

    for sev in ('P0', 'P1', 'P2'):
        items = findings.get(sev, [])
        if not items:
            continue
        label, desc = SEV_META[sev]
        lines.append(f'### {label}（共 {len(items)} 项）')
        lines.append(f'> {desc}')
        lines.append('')
        for idx, raw in enumerate(items, 1):
            short_title, why, cons, fix = explain_finding(raw)
            lines.append(f'#### {idx}. {short_title}')
            lines.append(f'- **发现了什么**：`{raw}`')
            lines.append(f'- **通俗解释**：{why}')
            lines.append(f'- **不改会怎样**：{cons}')
            lines.append(f'- **建议怎么改**：{fix}')
            lines.append('')
    return lines


def render_sch_report(rep, title='原理图与物料清单白话体检报告', style='friendly'):
    findings = rep.get('findings', {'P0': [], 'P1': [], 'P2': []})
    s = rep.get('summary', {})
    if style == 'concise':
        lines = [
            f'# {title}', '',
            f'> **Health Score**: `{rep["score"]} / 100` | **Nets**: `{s.get("totalNets")}` | **Components**: `{s.get("totalComponentsInNetlist")}` | **Read-Only**: `true`',
            '', '## 1. Findings (P0 / P1 / P2)',
        ]
        for sev in ('P0', 'P1', 'P2'):
            items = findings.get(sev, [])
            lines.append(f'### {sev} ({len(items)})')
            lines.extend([f'- {it}' for it in items] if items else ['- None (PASS)'])
        lines += ['', '## 2. Discovered Power & Ground Rails', '| Rail | Pins | ICs | Caps |', '| :--- | :---: | :---: | :---: |']
        for r in rep.get('powerRails', []) + rep.get('gndRails', []):
            lines.append(f'| `{r["net"]}` | {r["pins"]} | {r["icCount"]} | {r["capCount"]} |')
        return '\n'.join(lines) + '\n'

    p0, p1, p2 = len(findings['P0']), len(findings['P1']), len(findings['P2'])
    bom = rep.get('bomAudit')
    lines = [
        f'# {title}', '',
        '## 一、一句话总评', '',
        f'> {_verdict_banner(rep.get("score", 0), p0, p1, p2, "原理图拓扑体检")}',
        f'> 本次分析为**纯只读检查**（不修改你的原工程），共扫描 `{s.get("totalComponentsInNetlist", 0)}` 个元器件、`{s.get("totalNets", 0)}` 条连接网络。',
        '',
    ]
    lines += _render_issue_cards(findings)

    # Full plain-language checklist
    sp_cnt = s.get('singlePinNets', 0)
    sp_str = '✅ 0 处悬空' if sp_cnt == 0 else f'🔴 {sp_cnt} 处悬空'
    lines += [
        '## 三、全项“白话体检清单”（看看都帮你排除了哪些坑）', '',
        '| 检查项目 | 实测状态 | 说人话是什么意思 |',
        '| :--- | :---: | :--- |',
        f'| **单端悬空线排查** | {sp_str} | 检查有没有“电线只连了一头”的漏连或网络标号拼写错误 |',
        f'| **电源树与退耦电容** | 共识别 `{s.get("powerRailsCount", 0)}` 路电源、`{s.get("gndRailsCount", 0)}` 路地线 | 核对每路给芯片供电的电源是不是都配了“蓄水池”滤波电容，防止上电掉压重启 |',
        f'| **I2C 通信上拉检查** | 扫描 `{s.get("i2cNetsChecked", 0)}` 条 I2C 线 | 确认 SCL/SDA 是否接了上拉电阻，防止屏幕/传感器通信卡死 |',
        f'| **Type-C CC 识别电阻** | 扫描 `{s.get("usbCcNetsChecked", 0)}` 条 CC 线 | 确认插双头 Type-C 充电头时能不能正常握手出 5V 电 |',
        f'| **MOS 管栅极保护** | 扫描 `{s.get("mosGateNetsChecked", 0)}` 条栅极驱动线 | 确认大功率 MOS 管有下拉/限流电阻，防止上电瞬间误通电或振铃发烫 |',
    ]
    if bom:
        sync_ok = not bom.get('inNetlistOnly') and not bom.get('inBomOnly')
        lcsc_cnt = bom.get('missingLcscCount', 0)
        dup_cnt = len(bom.get('duplicatePassiveGroups', []))
        lines += [
            f'| **原理图与 BOM 对账** | {"✅ 完全一致" if sync_ok else "🔴 数量对不上"} | 确认画出来的元件和采购单 1:1 对应，不会漏买料 |',
            f'| **立创商城编号（C码）** | {"✅ 全部齐全" if lcsc_cnt == 0 else f"🟡 缺 {lcsc_cnt} 项"} | 确认所有料都有立创 C 编号，方便直接一键配单或嘉立创 SMT |',
            f'| **阻容合并省换料费** | {"✅ 无重复拆行" if dup_cnt == 0 else f"🟢 有 {dup_cnt} 组可合并"} | 把同阻值同封装的阻容归成一个料号，贴片时可少交换料费 |',
        ]
    lines += [
        '',
        '## 四、人工最后一眼核对提醒',
        '- **芯片引脚定义与电源电压**：工具能查出“有没有接通”，但建议你肉眼再确认一眼关键芯片的输入耐压（例如 24V 有没有误接到 3.3V 口）。',
        '- **外接插座线序**：确认 485、电源输入、下载口、屏幕插座的排针顺序和你手头的线材一一对应，防止插反烧板。',
        '',
        '## 五、附录：原始技术参数明细（供深入排查）',
        '',
        '| 电源/地网络 | 连接引脚数 | 挂接芯片(IC)数 | 滤波/退耦电容数 |',
        '| :--- | :---: | :---: | :---: |',
    ]
    for r in rep.get('powerRails', []) + rep.get('gndRails', []):
        lines.append(f'| `{r["net"]}` | {r["pins"]} | {r["icCount"]} | {r["capCount"]} |')
    return '\n'.join(lines) + '\n'


def render_pcb_report(rep, title='PCB 深度体检白话报告', style='friendly'):
    b = rep.get('board', {})
    c = rep.get('components', {})
    r = rep.get('routing', {})
    sk = rep.get('silkscreen', {})
    d = rep.get('drc', {})
    pours = rep.get('pours', {})
    findings = rep.get('findings', {'P0': [], 'P1': [], 'P2': []})

    if style == 'concise':
        lines = [
            f'# {title}', '',
            f'> **Health Score**: `{rep.get("score", 0)} / 100` | **Size**: `{b.get("widthMm")} × {b.get("heightMm")} mm` | **DRC Cats**: `{d.get("errorCategories")}` | **Unrouted**: `{d.get("ratlinesTotal")}` | **Read-Only**: `true`',
            '', '## 1. Findings (P0 / P1 / P2)',
        ]
        for sev in ('P0', 'P1', 'P2'):
            items = findings.get(sev, [])
            lines.append(f'### {sev} ({len(items)})')
            lines.extend([f'- {it}' for it in items] if items else ['- None (PASS)'])
        lines += [
            '', '## 2. Key Board Metrics',
            f'- **Components**: `{c.get("total")}` (`Top: {c.get("top")}` / `Bottom: {c.get("bottom")}`), Fiducials detected: `{c.get("fiducialsDetected")}`',
            f'- **Routing**: `{r.get("tracksTotal")}` tracks (`byLayer={r.get("tracksByLayer")}`), min width `{r.get("minTrackMil")} mil`, vias `{r.get("viasTotal")}` (micro-vias `<0.3mm`: `{r.get("microViasCount")}`)',
            f'- **Pours**: `{pours.get("count")}` (dead-copper risk `preserveSilos=true`: `{pours.get("deadCopperRiskPours")}`)',
            f'- **Silkscreen (Top)**: `{sk.get("topCount")}` items — overlaps `{sk.get("overlapsCount")}`, via hits `{sk.get("viaHitsCount")}`, thin `<5mil` `{sk.get("thinSilkCount")}`, median dist `{sk.get("medianEdgeDistMm")} mm` (`>2.5mm`: `{sk.get("over2_5mmCount")}`, `>4mm`: `{sk.get("over4_0mmCount")}`)',
            f'- **Edge Stress**: MLCC `<3mm` from edge `{rep.get("mlccNearEdgeCount")}`, copper `<0.45mm` from edge `tracks={r.get("tracksNearEdgeCount")}, vias={r.get("viasNearEdgeCount")}`',
        ]
        return '\n'.join(lines) + '\n'

    p0, p1, p2 = len(findings['P0']), len(findings['P1']), len(findings['P2'])
    by_layer = r.get('tracksByLayer') or {}
    l15_cnt = by_layer.get('15', by_layer.get(15, 0))
    tracks_total = r.get('tracksTotal', 0) or 0
    dead_pours = pours.get('deadCopperRiskPours', 0)
    mlcc_edge = rep.get('mlccNearEdgeCount', 0)
    cu_edge = (r.get('tracksNearEdgeCount', 0) or 0) + (r.get('viasNearEdgeCount', 0) or 0)
    silk_fonts = sk.get('fontFamilies') or {}
    font_desc = '、'.join(f'{k}({v}处)' for k, v in silk_fonts.items()) if silk_fonts else '未区分'
    sync_diff = rep.get('syncDiff')

    lines = [
        f'# {title}', '',
        '## 一、一句话总评', '',
        f'> {_verdict_banner(rep.get("score", 0), p0, p1, p2, "PCB 实机只读体检")}',
        f'> 本次体检为**纯只读模式**（零改动你的 PCB），板子尺寸 **`{b.get("widthMm")} × {b.get("heightMm")} mm`**，共检查 `{c.get("total", 0)}` 颗器件、`{tracks_total}` 段走线、`{r.get("viasTotal", 0)}` 颗过孔和 `{sk.get("topCount", 0)}` 处顶层丝印。',
        '',
    ]
    lines += _render_issue_cards(findings)

    drc_cats = d.get('errorCategories', 0)
    rat_cnt = d.get('ratlinesTotal', 0)
    drc_str = '✅ 0 个错误' if drc_cats == 0 else f'🔴 {drc_cats} 类报错'
    rat_str = '✅ 0 根飞线（100% 连完）' if rat_cnt == 0 else f'🔴 剩 {rat_cnt} 根没连'
    lines += [
        '## 三、全项“白话体检清单”（每一项都帮你查清楚了）', '',
        '| 检查项目 | 你的板子现状 | 说人话是什么意思 |',
        '| :--- | :---: | :--- |',
        f'| **短路与间距规则（DRC）** | {drc_str} | 检查全板有没有两根线靠太近短路、焊盘打架或违规 |',
        f'| **连通性（未布通飞线）** | {rat_str} | 确认所有该接通的电路都已经用铜线实打实连好了，不用事后飞线 |',
        f'| **最细走线与过孔安全** | 最细 `{r.get("minTrackMil")} mil` / 微孔 `{r.get("microViasCount", 0)}` 个 / 窄焊环 `{r.get("smallAnnularVias", 0)}` 个 | 走线够粗不容易断，过孔铜环够厚钻不破，也不用交微孔加价费 |',
        f'| **主参考地平面完整度** | 内层地（L2）仅借用 `{l15_cnt}` 段线 | {"第 2 层几乎是一整张完整的参考地铜皮，抗干扰和测温/通信稳定性非常出色" if l15_cnt <= 20 else "内层地平面穿插了较多走线，建议尽量把信号挪回顶/底层以提升抗干扰能力"} |',
        f'| **铺铜与“死铜/孤岛”** | `{pours.get("count", 0)}` 块铺铜，`{dead_pours}` 块孤铜风险 | {"所有铺铜都关闭了孤岛，板子上没有乱飘惹干扰的碎铜皮" if dead_pours == 0 else "有铺铜勾选了保留孤岛，碎铜皮容易像小天线一样招惹噪声"} |',
        f'| **板边防切坏/防开裂** | 贴片电容靠边 `{mlcc_edge}` 颗 / 铜皮靠边 `{cu_edge}` 处 | {"板边留白充足，切板和拧螺丝时既切不到走线，也不容易把脆弱的陶瓷电容掰裂" if (mlcc_edge == 0 and cu_edge == 0) else "边缘离电容或走线偏近，切板/装外壳时有受损风险"} |',
        f'| **手工焊接丝印质量** | 重叠 `{sk.get("overlapsCount", 0)}` / 压孔 `{sk.get("viaHitsCount", 0)}` / 中位边距 `{sk.get("medianEdgeDistMm")} mm` | 字体为 {font_desc}；{"编号紧挨元件且没有互相打架或压在过孔上，拿烙铁手工焊板一眼就能找准" if (sk.get("overlapsCount", 0) == 0 and sk.get("viaHitsCount", 0) == 0) else "存在重叠或压孔丝印，印出来容易看不清，建议一键重排"} |',
    ]
    if sync_diff:
        ok_sync = not sync_diff.get('inSchOnly') and not sync_diff.get('inPcbOnly')
        lines.append(
            f'| **原理图与 PCB 同步** | {"✅ 完全一致 (" + str(sync_diff.get("pcbCount")) + " 颗)" if ok_sync else "🔴 存在漏件/多件"} | 确认画好的原理图元件一个不漏全搬到了 PCB 上 |'
        )

    # Cost & soldering advice
    eco = b.get('economy100x100', False)
    top_cnt = c.get('top', 0)
    bot_cnt = c.get('bottom', 0)
    lines += [
        '',
        '## 四、打样省钱 & 手工焊接贴士',
        f'- **嘉立创经济档判定**：当前尺寸 **`{b.get("widthMm")} × {b.get("heightMm")} mm`** — '
        f'{"✅ 稳稳卡在 `≤ 100 × 100 mm` 经济特价档内，不触发超大板加价！" if eco else "⚠️ 超过 `100 × 100 mm`，下单会按面积计价，如外壳允许可适当缩框省钱。"}',
        f'- **单面 / 双面贴片判定**：顶层 `{top_cnt}` 颗 / 底层 `{bot_cnt}` 颗 — '
        f'{"✅ 全部元件都在顶层（单面贴片），发 SMT 只需一块钢网和一次过炉，最省钱，自己拿加热台/烙铁焊也最省心！" if bot_cnt == 0 else f"ℹ️ 底层有 {bot_cnt} 颗元件，发 SMT 会触发双面贴片费；若只有少量阻容可考虑移回顶层。"}',
        f'- **过孔工艺费判定**：`{r.get("viasTotal", 0)}` 颗过孔中 `< 0.3 mm` 微孔为 `{r.get("microViasCount", 0)}` 颗 — '
        f'{"✅ 全部属于免费标准经济过孔，无微孔加价。" if r.get("microViasCount", 0) == 0 else "⚠️ 含微孔，打样可能会产生额外微孔工艺费。"}',
        '- **装机人工最后核对**：装大功率 TO-220 器件散热片时，务必确认背板是否带电（需不需要硅胶绝缘垫片和绝缘粒）；通电前先用万用表蜂鸣档测一遍电源对地阻值，确认无短路再上电。',
        '',
        '## 五、附录：原始技术参数明细（供深入排查）',
        f'- **各层走线分布**：总计 `{tracks_total}` 段 — 顶层(L1) `{by_layer.get("1", by_layer.get(1, 0))}`、底层(L4) `{by_layer.get("2", by_layer.get(2, 0))}`、内电1(L2) `{l15_cnt}`、内电2(L3) `{by_layer.get("16", by_layer.get(16, 0))}`',
        f'- **过孔与铺铜**：过孔 `{r.get("viasTotal", 0)}` 颗，铺铜 `{pours.get("count", 0)}` 块，禁布/隔离区 `{rep.get("regionsCount", 0)}` 处',
        f'- **丝印贴近度明细**：中位边距 `{sk.get("medianEdgeDistMm")} mm`（注：大电感、大电解电容因为两只引脚在正中间，按引脚框测出的距离会天然包含半个外壳宽度，实际丝印已紧贴外壳边缘）',
    ]
    return '\n'.join(lines) + '\n'


def render_mfg_report(rep, title='嘉立创生产交付包白话体检报告', style='friendly'):
    findings = rep.get('findings', {'P0': [], 'P1': [], 'P2': []})
    g = rep.get('gerber')
    bom = rep.get('bom')
    cpl = rep.get('cpl')
    sync = rep.get('sync')

    if style == 'concise':
        lines = [
            f'# {title}', '',
            f'> **Health Score**: `{rep["score"]} / 100` | **Read-Only Offline Audit**: `true`',
            '', '## Findings (P0 / P1 / P2)',
        ]
        for sev in ('P0', 'P1', 'P2'):
            items = findings.get(sev, [])
            lines.append(f'### {sev} ({len(items)})')
            lines.extend([f'- {it}' for it in items] if items else ['- None (PASS)'])
        return '\n'.join(lines) + '\n'

    p0, p1, p2 = len(findings['P0']), len(findings['P1']), len(findings['P2'])
    lines = [
        f'# {title}', '',
        '## 一、一句话总评', '',
        f'> {_verdict_banner(rep.get("score", 0), p0, p1, p2, "离线生产交付包体检")}',
        '> 本次检查直接对即将上传给板厂的 **Gerber 制版压缩包 + BOM 物料表 + CPL 贴片坐标** 做离线验货，不依赖任何 EDA 软件。',
        '',
    ]
    lines += _render_issue_cards(findings)

    lines += [
        '## 三、全项“白话验货清单”（发厂前把关每一份文件）', '',
        '| 验货项目 | 实测结果 | 说人话是什么意思 |',
        '| :--- | :---: | :--- |',
    ]
    if g:
        empty_cnt = len(g.get('emptyFiles') or [])
        paste_desc = '仅顶层钢网' if (g.get('hasPasteTop') and not g.get('hasPasteBottom')) else ('双面钢网' if (g.get('hasPasteTop') and g.get('hasPasteBottom')) else '无钢网层')
        lines.append(
            f'| **Gerber 制版文件完整性** | `{g.get("fileCount")}` 个文件 / `{g.get("detectedCopperLayers")}` 层板 / 空文件 `{empty_cnt}` 个 | '
            f'{"线路、阻焊、丝印、板框、钻孔齐全且无空文件，可以直接上传嘉立创下单" if (p0 == 0 and empty_cnt == 0) else "压缩包里缺关键图纸或有空文件，发厂会被打回"} |'
        )
        lines.append(
            f'| **SMT 钢网层（Paste）** | {paste_desc} | 决定贴片厂给你开几面锡膏钢网，单面钢网最省钱 |'
        )
    if bom:
        miss = bom.get('missingLcscCount', 0)
        lines.append(
            f'| **BOM 物料清单** | `{bom.get("lineItems")}` 种料号 / 共 `{bom.get("totalRefs")}` 颗器件 / 缺 C 码 `{miss}` 项 | '
            f'{"所有物料都有立创商城编号，可直接一键导入下单" if miss == 0 else "有部分料号缺立创 C 编号，提交 SMT 前需手动补齐"} |'
        )
    if cpl:
        col_cnt = len(cpl.get('coordCollisions') or [])
        lines.append(
            f'| **CPL 贴片坐标与防撞件** | 顶层 `{cpl.get("topCount")}` / 底层 `{cpl.get("bottomCount")}` / 坐标重叠 `{col_cnt}` 处 | '
            f'{"全顶层单面贴片且没有两个元件叠在同一个点上，贴片机不会撞件" if (cpl.get("bottomCount", 0) == 0 and col_cnt == 0) else "请留意背面贴片费用或坐标重合告警"} |'
        )
    if sync:
        ok_sync = not sync.get('inBomOnly') and not sync.get('inCplOnly')
        lines.append(
            f'| **BOM 与 CPL 一一对应** | {"✅ 100% 匹配" if ok_sync else "🟡 存在位号差异"} | 确认买回来的每一颗料，在坐标文件里都有确切的贴装位置 |'
        )

    lines += [
        '',
        '## 四、嘉立创下单核对小抄',
        '- 上传 **Gerber.zip** 后，请核对页面自动识别的**板层数**与**外形尺寸**是否与你的设计一致；',
        '- 4 层板若需标准阻抗匹配，层压结构通常勾选 `JLC04161H-7628`（外层 1oz / 内层 0.5oz / 1.6mm 板厚）；',
        '- 如同步做 SMT 贴片，再上传 **BOM** 和 **CPL**，并在嘉立创 3D 预览里重点看一眼**二极管极性、芯片一脚圆点方向、电解电容正负极**是否和丝印一致。',
        '',
        '## 五、附录：原始文件核验数据',
        f'- **Gerber**：`{g}`',
        f'- **BOM**：`{bom}`',
        f'- **CPL**：`{cpl}`',
        f'- **BOM/CPL 同步差集**：`{sync}`',
    ]
    return '\n'.join(lines) + '\n'
