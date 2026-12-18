# 证据关系与变化影响范围

2026-12-18 · 设计说明，供评审。本文用[现有接口](SEMANTICS_V1.md)解释可复算的行为。下文的证据分组与新增材料比对仍是候选设计，没有扩展公开类型、引入存储或启动后台任务。

## 先分开三种判断

| 问题 | 当前能够得到的事实 | 需要额外依据的部分 |
| --- | --- | --- |
| 摘录对应哪个原件 | `Evidence.verify` 比对准确的来源身份、全件摘要与 UTF-8 区间 | 同一段原文能否支持特定说法 |
| 某个结论使用了哪些输入 | `Claim.links()` 为定义产生 `depends` 边，为来源产生 `cites` 边 | 引用可能支持、反对、只谈到一部分，或与结论无关 |
| 某个输入变化会触及什么 | `impact` 在给定关系快照内计算下游可达性 | 新发现的独立材料是否会推翻旧结论，快照外还有多少缺失关系 |

边由输入指向使用者。`depends`、`cites`、`supports` 参与传播。`supports` 表示调用方已经提供这种关系，库不据此证明主张正确。`related` 只建立关联，不传播。多条摘录可以折成同一条来源边，必须保留原始摘录才能查到各个区间和反例。

## 一份新观测不一定在旧关系图中

记录 A 第一版写“样地甲五月开花”。报告采用了这条记录。A 后来修订，独立观测 C 又给出不同月份。下面的代码只查依赖，不判定哪次观测准确。安装本库或按[源码示例](../README.md#quickstart)设置导入路径即可运行。

```python
from knowledge_semantics import Claim, Evidence, Ref, Relation, impact

old = Ref("record", "A", "1")
new = Ref("record", "A", "2")
extra = Ref("record", "C", "1")
raw = "样地甲五月开花。".encode()
piece = Evidence.extract(old, raw, 0, len(raw))
piece.verify(old, raw)
claim = Claim(Ref("claim", "flower", "1"), piece.quote, (), (piece,))
report = Ref("report", "spring", "1")
edges = claim.links() + (Relation(claim.ref, "depends", report),)

assert set(impact((old,), edges).affected) == {claim.ref, report}
assert impact((new,), edges).unobserved == (new,)
assert impact((extra,), edges).unobserved == (extra,)
linked = edges + (Relation(extra, "related", report),)
result = impact((extra,), linked)
assert result.affected == () and result.unobserved == ()

# 文字相同，出现位置和证据身份仍需分开。
record = Ref("record", "D", "1")
twice = raw + raw
left = Evidence.extract(record, twice, 0, len(raw))
right = Evidence.extract(record, twice, len(raw), len(twice))
for excerpt in (left, right):
    excerpt.verify(record, twice)
assert left.quote == right.quote and left.start != right.start
pair = Claim(Ref("claim", "pair", "1"), left.quote, (), (left, right))
assert pair.evidence == (left, right)
assert pair.links() == (Relation(record, "cites", pair.ref),)
try:
    piece.verify(new, raw)
except ValueError:
    pass
else:
    raise AssertionError("accepted another version with identical bytes")
```

最后一次查询返回两个空元组。C 在快照中出现过，通向报告的唯一边不传播影响。此时无法据此判定 C 和旧结论没有分歧。`unobserved` 只记录输入根中未出现的对象，不能度量全库覆盖。

## 两种变化分开处理

1. **同一来源修订。** 由来源持有方确认新旧版本的对应关系。用实际被依赖的旧版本查影响，保留新版本作为待比较输入。不能单靠标题相似、文本相同或记录到达顺序建立替代关系。并行有效的版本须各自保留。
2. **独立新增来源。** 从调用方给出的明确范围中另找候选。比对对象、属性、适用条件、计量单位、事件发生时间和记录时间。月份不同可能来自不同年份或样地。时间基准不全时保留不确定性。未找到候选须附检查范围。
3. **汇总。** 同一受影响对象可以去重，触发原因和摘录逐项保留。查不到资料、资料不可读、已核对但无法判断、明确反对分别表示。输入没有证据时由调用方记录缺口，不能创建空证据 `Claim`。

## 怎样保留组合证据

例中 D 的两个位置都能定位，但只有一个来源版本。比较时分别保留摘录的身份和在判断中承担的作用，不能从一条关系边还原两个位置，也不能把两处出现当成两次独立观测。

下表是未来判断记录的验收例，现有依赖查询不负责得出这些结论。假设结论是“本年度样地甲在五月开花”，比较时要求年份、样地与事件均一致。

| 输入变化 | 预期解释 |
| --- | --- |
| 记录只写“样地甲五月开花”，未给年份 | 可定位，年度待核 |
| 另有能完整绑定这条记录的当年调查批次表 | 记录和批次表联合支持。撤下批次表后，不能保留年度判断 |
| 批次表只对应同名样地，缺少准确的记录绑定 | 缺前提，不能按名称自动拼接 |
| 同一条件下另有独立观测明确称整月未开花 | 保留支持组和反对组。调换顺序、复制同源摘录都不消除分歧 |
| 新观测只记录某日未开花，或未记开花情况 | 单日观察与未记录都不能推出整月未开花 |

## 候选设计及反向检验

如果多种调用方确实需要共享判断结果，优先用独立的判断记录表达下列信息。现有 `Relation` 类型封闭，不应把新含义塞进 `related` 或改变既有遍历行为。

- 记录准确的主张版本、最小可核实内容、证据出现位置、联合依据组、适用条件与定义版本。支持与反对可以并存。对证据组的结论不自动分派给每个成员。
- 保留判断方法、版本和依据。区分仅有引用、尚未判断、判断失败及明确无依据。同源转述维持同一来源族，血缘未知时不主张相互独立。
- 调换正反依据次序后仍应看见双方。只变来源版本而不变字节也要重新核对身份。旧图没有新来源、只有普通关联、重复路径、环和缺少定义时，均要验证覆盖和未决原因。
- 权限、检索范围、持久化与最终处置由调用方负责。此库不自动检索新材料、不调用模型，也不替调用方规定业务阈值。

[接口实现](../src/knowledge_semantics/__init__.py) · [依赖查询测试](../tests/test_semantics.py) · [独立对照](../tests/test_consistency.py)
