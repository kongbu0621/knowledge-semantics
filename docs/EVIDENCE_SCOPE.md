# 证据关系与变化影响范围

2026-12-18 · 设计说明，供评审。本文用[现有接口](SEMANTICS_V1.md)解释可复算的行为。下文的证据分组与新增材料比对仍是候选设计，没有扩展公开类型、引入存储或启动后台任务。

## 先分开三种判断

| 问题 | 当前能够得到的事实 | 需要额外依据的部分 |
| --- | --- | --- |
| 摘录对应哪个原件 | `Evidence.verify` 比对准确的来源身份、全件摘要与 UTF-8 区间 | 同一段原文能否支持特定说法 |
| 某个结论使用了哪些输入 | `Claim.links()` 为定义产生 `depends` 边，为来源产生 `cites` 边 | 引用可能支持、反对、只谈到一部分，或与结论无关 |
| 某个输入变化会触及什么 | `impact` 在给定关系快照内计算下游可达性 | 新发现的独立材料是否会推翻旧结论，快照外还有多少缺失关系 |

边由输入指向使用者。`depends`、`cites`、`supports` 参与传播。`supports` 表示调用方已经提供这种关系，库不据此证明主张正确。`related` 只建立关联，不传播。多条摘录可以折成同一条来源边，必须保留原始摘录才能查到各个区间和反例。

下文的调查 A、记录 A 和笔记 A 是三份不同材料，分别使用 `survey`、`record` 和 `note` 命名空间。汇总示例时按完整的 `Ref` 识别来源和主张。同一来源版本须对应同一份原件，同一主张版本也须保留其原有正文、定义和有序证据。

## 一份新观测不一定在旧关系图中

调查 A 第一版写“样地甲五月开花”。报告采用了这条记录。A 后来修订，独立观测 C 又给出不同月份。下面的代码只查依赖，不判定哪次观测准确。安装本库或按[源码示例](../README.md#quickstart)设置导入路径即可运行。

```python
from collections import Counter
from knowledge_semantics import Claim, Evidence, Ref, Relation, impact

old = Ref("survey", "A", "1")
new = Ref("survey", "A", "2")
extra = Ref("record", "C", "1")
raw = "样地甲五月开花。".encode()
piece = Evidence.extract(old, raw, 0, len(raw))
piece.verify(old, raw)
claim = Claim(Ref("claim", "plot", "1"), piece.quote, (), (piece,))
report = Ref("report", "spring", "1")
edges = claim.links() + (Relation(claim.ref, "depends", report),)

assert set(impact((old,), edges).affected) == {claim.ref, report}
assert impact((new,), edges).unobserved == (new,)
assert impact((extra,), edges).unobserved == (extra,)
linked = edges + (Relation(extra, "related", report),)
result = impact((extra,), linked)
assert result.affected == () and result.unobserved == ()

# 两份局部快照各缺一条边，A 和报告在两边都出现。
partial = claim.links() + (Relation(extra, "related", report),)
through = impact((old,), edges)
short = impact((old,), partial)
assert short.edge_count == through.edge_count == 2
assert short.unobserved == through.unobserved == ()
assert short.affected == (claim.ref,)
assert report in through.affected and report not in short.affected

# 把路径的两段放在不同页，页内的排列不影响查询。
first = tuple(edge for edge in linked if edge.source == old)
second = tuple(edge for edge in linked if edge.source != old)
page1 = impact((old,), first)
page2 = impact((old,), second)
assert page2.unobserved == (old,)
assert report not in page1.affected + page2.affected
assert Counter(first + second) == Counter(linked)  # 对照分页前留存的完整关系
assert report in impact((old,), first + second).affected

# 输入记录和使用该记录的主张同时变化。
roots = (old, claim.ref)
batch = impact(roots, linked)
assert batch.affected == (report,) and batch.unobserved == ()
assert batch.edge_count == 3  # 包含不传播的 related
assert batch == impact(roots[::-1], linked[::-1])
targets = {root: set(impact((root,), linked).affected) for root in roots}
assert targets[old] == {claim.ref, report}
assert targets[claim.ref] == {report}
assert (targets[old] | targets[claim.ref]) - set(roots) == set(batch.affected)
assert impact((old, claim.ref, report), linked).affected == ()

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
# 只改第二段，第一段的字节、坐标和来源标识都保持。
from knowledge_semantics import check_sources

different = raw + "样地甲六月开花。".encode()
same_quote = Evidence.extract(record, different, 0, len(raw))
assert same_quote.quote == left.quote and same_quote.digest != left.digest
check_sources((left,))  # 单条描述内部一致，尚未对照独立原件。
try:
    left.verify(record, different)
except ValueError as error:
    assert str(error) == "source, version, digest or quote does not match"
else:
    raise AssertionError("accepted changes outside the excerpt")
try:
    check_sources((left, same_quote))
except ValueError as error:
    assert str(error) == "conflicting source version"
else:
    raise AssertionError("accepted two full digests for one source version")

try:
    piece.verify(new, raw)
except ValueError as error:
    assert str(error) == "source, version, digest or quote does not match"
else:
    raise AssertionError("accepted another version with identical bytes")
```

只给 C 且仅有普通关联时，查询的两个结果元组均为空。C 在快照中出现过，通向报告的唯一边不传播影响。此时无法据此判定 C 和旧结论没有分歧。`unobserved` 只记录输入根中未出现的对象，不能度量全库覆盖。

<a id="partial-snapshot"></a>

## 变化起点都找到了，影响范围就完整吗

上例把同一张三条边的图拆成两个对照。第一份保留 A 到主张、主张到报告的依赖。第二份保留 A 到主张的依赖和 C 与报告的普通关联。两份快照都含有 A 和报告，关系总数都是两条。查询 A 时，第二份缺少主张到报告的依赖，所以只返回主张。

若第二页丢了 C 与报告的普通关联，从 A 出发仍能找到报告，单独查询 C 时它却会出现在 `unobserved` 中。示例用分页前留存的完整关系逐条核对起点、种类、终点和出现次数。仅凭总条数相同或一条路径可达，无法确认取回的是同一份完整快照。

调用方应区分已核齐的关系快照与局部结果。分页未读完、关系暂不可用或范围改变时，只列出在这次范围内能确认的影响，不从结果中消失推断原依赖已经解除。逐页查询后合并结果也可能丢失跨页路径。需要完整判断时，在同一范围和版本下核齐允许使用的关系，再计算一次。无法核齐则保留未知。

<a id="excerpt-scope"></a>

## 摘录没变时还要核对什么

D 的两份临时副本中，第一段完全相同，第二段的月份不同。例中故意沿用同一版本标识，`check_sources` 会拒绝这两份互相冲突的描述。只有第一条描述时，单靠一致性检查发现不了原件的变化。调用方须按原身份独立取得完整字节，再用 `verify` 核对。只有摘录时应保留“全件未核”的状态，不把摘录的摘要当作全件摘要。

核过全件只说明原件与记录相符。若调用方仅选了第一段，第二段不因经过校验就成为已选依据。核对时分别保留全件身份、选段的原件坐标和真正引用的范围。原件不可用、同一版本内容矛盾、另有新版本是三种情况。最后一种可以单独比较新旧内容，不能用新件覆盖旧件。

<a id="blank-range"></a>

## 能核对到字节，摘录里就有文字吗

以一行字节序标记和换行开头的观测记录为例。下列三个范围来自同一个原件，均按 UTF-8 字节计算。

```python
from knowledge_semantics import Evidence, Ref

record = Ref("record", "May", "1")
data = "\ufeff\r\n五月开花。".encode()
prefix = Evidence.extract(record, data, 0, 5)
prefix.verify(record, data)
assert prefix.quote == "\ufeff\r\n"
assert not prefix.quote.replace("\ufeff", "").strip()

try:
    Evidence.extract(record, data, 3, 5)
except ValueError as error:
    assert str(error) == "nonblank text required"
else:
    raise AssertionError("accepted CRLF alone")

line = Evidence.extract(record, data, 5, len(data))
line.verify(record, data)
assert line.quote == "五月开花。" and line.digest == prefix.digest
```

在 0.1.0a1 中，`str.strip()` 会去掉回车和换行，保留 U+FEFF。因此，只有 CRLF 的摘录会被拒绝，前五个字节却可以通过定位与原件核对。若调用方要求摘录在排除空白和 U+FEFF 后仍有文字，可对副本做上面的判断。保留原件和原区间，不能用去掉前缀后的坐标读原件，也不能自动把下一行补作证据。即使第二行有文字，也须另核它是否回答了具体问题。

<a id="multiple-roots"></a>

## 同时变化时，谁需要复核

沿用上面的 A → 主张 → 报告。只查 A，返回主张和报告。把主张也列为起点，`affected` 只剩报告。三个对象都列为起点时，即使依赖边一条没少，`affected` 也为空。调用方若只保留返回的下游，就会漏记直接变化的对象。

- 单列直接变化的准确版本，保留在快照中未见的起点。合并查询返回的是所有可达对象去掉**全部起点**，无法从中恢复每个起点的贡献。
- 需要解释触发原因时，可像例中那样在同一快照上逐个起点核对，保留“起点 → 可达对象”。例如报告只需列一次，却有两个触发起点。可达性不说明存在直接边，更不表示两份独立观测。需要展示路径时再核对实际关系及原始摘录。
- `edge_count` 统计传入的全部关系，包括普通关联和其他分支。不可将它用作传播次数、已检查的证据条数或覆盖率分母。

**反向复核。** 取三个节点，九个有向位置（含自环）各选 `depends` 或 `related`，遍历 512 个快照与 7 种非空起点组合。每次从起点集合出发，连续三次把已到达节点经 `depends` 指向的对象加入集合，最后去掉全部起点。源码和安装包各 3,584 次与 `impact` 一致，反转起点和边的顺序也一致。若直接合并逐起点结果却忘记去掉整批起点，1,824 次会多报，其中 792 次合并查询本应返回空的下游集合。这些计数只针对上述构造，不代表实际数据的发生率。未见起点另见前面的 C 例。

## 两种变化分开处理

1. **同一来源修订。** 由来源持有方确认新旧版本的对应关系。用实际被依赖的旧版本查影响，保留新版本作为待比较输入。不能单靠标题相似、文本相同或记录到达顺序建立替代关系。并行有效的版本须各自保留。
2. **独立新增来源。** 从调用方给出的明确范围中另找候选。比对对象、属性、适用条件、计量单位、事件发生时间和记录时间。月份不同可能来自不同年份或样地。时间基准不全时保留不确定性。未找到候选须附检查范围。
3. **汇总。** 同一受影响对象可以去重，触发原因和摘录逐项保留。查不到资料、资料不可读、已核对但无法判断、明确反对分别表示。输入没有证据时由调用方记录缺口，不能创建空证据 `Claim`。

<a id="reuse"></a>

## 同一句话被引四次，怎样保留顺序

A、B 两份记录的字节完全一样，各有两行“五月开花。”。一次核对按顺序使用 A 第二行、A 第一行、B 第一行，另一次又用 A 第一行。调用方需要保留四次使用及其所属判断。传给单个 `Claim` 的摘录则须互不重复。判断重复时要比较完整的 `Evidence`，仅凭引文或摘要合并会丢失位置或来源。

```python
from knowledge_semantics import Claim, Evidence, Ref, Relation, check_sources

a, b = Ref("record", "A", "1"), Ref("record", "B", "1")
data = "五月开花。\n".encode() * 2
first = Evidence.extract(a, data, 0, 16)
second = Evidence.extract(a, data, 16, 32)
other = Evidence.extract(b, data, 0, 16)
again = Evidence.extract(a, data, 0, 16)
uses = ((second, first, other), (again,))
claims = [Claim(Ref("claim", "flower", str(i)), "五月开花。", (), row)
          for i, row in enumerate(uses, 1)]
assert tuple(c.evidence for c in claims) == uses
assert claims[0].links() == (Relation(a, "cites", claims[0].ref),
                             Relation(b, "cites", claims[0].ref))
assert claims[1].links() == (Relation(a, "cites", claims[1].ref),)
assert first == again and first != second and first != other
first.verify(a, data)
try:
    first.verify(b, data)
except ValueError as exc:
    assert str(exc) == "source, version, digest or quote does not match"
else:
    raise AssertionError("accepted another record with identical bytes")

distinct = tuple(dict.fromkeys(e for row in uses for e in row))
assert distinct == (second, first, other)
check_sources(distinct)

for build in (check_sources, lambda row: Claim(claims[0].ref, "五月开花。", (), row)):
    try:
        build((first, second, again))
    except ValueError as exc:
        assert str(exc) == "duplicate item"
    else:
        raise AssertionError("repeated excerpt inside one input")
```

先检查每次判断的输入，再用单独构造的 `distinct` 核对整批摘录的一致性。保留 `uses` 中的分组和位置，不得预先去重来掩盖单次判断里的重复项。图中 A 和 B 有两个身份，独立观测次数仍需查明记录的来源。

<a id="overlap"></a>

## 同一原件的两个摘录能互相替代吗

一段记录写了样地和月份，后面才有观察结果。两次取材可以来自同一版本，指向同一位置附近，但可见的内容不同。下面先核实完整原件，再按原件的 UTF-8 字节坐标求交集。

```python
from dataclasses import replace
from knowledge_semantics import Evidence, Ref, check_sources

a = Ref("record", "south", "1")
raw = "南坡五月开花。\n\n北坡六月开花。".encode()
def read(start, end):
    e = Evidence.extract(a, raw, start, end)
    e.verify(a, raw)
    return e

sentence = read(0, 21)
subject = read(0, 12)
whole = read(0, len(raw))
next_line = read(23, len(raw))
check_sources((sentence, subject, whole, next_line))
assert subject.quote == "南坡五月"
assert len({e.digest for e in (sentence, subject, whole, next_line)}) == 1

def shared(left, right):
    # 同一摘录可以和自己比较。先检查描述之间是否有矛盾。
    check_sources((left,) if left == right else (left, right))
    if left.source != right.source:
        raise ValueError("incomparable source references")
    lo, hi = max(left.start, right.start), min(left.end, right.end)
    return (lo, hi) if lo < hi else None

assert shared(sentence, subject) == (0, 12)
assert shared(sentence, sentence) == shared(sentence, whole) == (0, 21)
assert sentence != whole
assert shared(sentence, next_line) is None
assert shared(next_line, sentence) is None
assert shared(subject, read(12, 21)) is None  # 首尾相接
assert shared(read(0, 23), read(21, len(raw))) == (21, 23)  # 仅两个换行

v2 = Ref("record", "south", "2")
copy = Evidence.extract(v2, raw, 0, 21)
copy.verify(v2, raw)
for other, reason in (
    (copy, "incomparable source references"),
    (Evidence.extract(Ref("record", "east", "1"), raw, 0, 21), "incomparable source references"),
    (Evidence.extract(Ref("note", "south", "1"), raw, 0, 21), "incomparable source references"),
    (Evidence.extract(a, raw + b"\n", 0, 21), "conflicting source version"),
    (replace(subject, quote="北坡五月"), "conflicting excerpts"),
):
    try:
        shared(sentence, other)
    except ValueError as error:
        assert str(error) == reason
    else:
        raise AssertionError(reason)
```

`shared` 是示例中的辅助函数。调用方仍须独立核实原件，`check_sources` 只能发现描述之间的矛盾。不同来源或版本即使逐字相同，也不能直接比较位置。只有同源同版且区间不相交时才返回 `None`。最后两项反例故意让全件摘要或重叠字节发生冲突，两者都应报错。

交集只表示共同覆盖的字节。例如 `[21, 23)` 只有两个换行，不能单独提取为有效摘录。即使完整包含同一句话，也要另读较长摘录里的限定条件、例外和反例。

<a id="citation-support"></a>

## 引文能定位，能否支持主张

沿用上例的原件 `record/south/1`，全文为“南坡五月开花。”和“北坡六月开花。”，中间隔两个换行。三条引文都能通过 `verify`。最后一列说明如何对照原文检查主张，`verify` 不会给出这些判断。

| 候选主张 | UTF-8 字节区间 | 实际摘录 | 所选片段的核对结果 |
| --- | --- | --- | --- |
| 南坡五月开花。 | `[0, 21)` | 南坡五月开花。 | 支持 |
| 北坡五月开花。 | `[0, 21)` | 南坡五月开花。 | 地点不符 |
| 南坡五月开花。 | `[0, 12)` | 南坡五月 | 缺少事件 |

第一条的地点、月份和事件都吻合。第二条把南坡写成了北坡。原件后一句写“北坡六月开花。”，据此仍无法判断北坡五月是否开花。第三条的摘录只有地点和月份，没说开花。复核时可以另列完整句子作补充依据，须保留当初实际引用的短片段。

第一条和第三条正文相同，选段不同，需分别记录。三条主张都保留各自的正文和 `cites` 关系。若调用方核定第一条后另加一条 `supports`，两种关系可以共用起点和终点。从原件出发，受影响的主张仍是这三条。单看可达对象无法分辨哪条获得了支持。

<a id="placements"></a>

## 一条主张在两个版本里出现，哪些位置需要复核

某条主张引用了笔记 A。报告第 2 版和第 3 版的正文完全相同，都写了两次“五月开花。”。第 2 版只有第一处采用了这条主张，第 3 版两处都采用了它。三处采用位置由调用方分别记录，无法从正文反推。传给 `impact` 的关系则按完整的起点、关系种类和终点计一次。重复传同一条边会被拒绝，仅按主张去重又会漏掉一个版本。

```python
from functools import cache
from knowledge_semantics import Claim, Evidence, Ref, Relation, impact

a = Ref("note", "A", "1")
line = "五月开花。".encode()
e = Evidence.extract(a, line, 0, len(line))
claim = Claim(Ref("claim", "month", "1"), e.quote, (), (e,))
v2, v3 = (Ref("report", "spring", n) for n in ("2", "3"))
texts = {r: line + b"\n\n" + line for r in (v2, v3)}
# 这些位置由调用方核定。仅凭文字相同不能建立依赖。
uses = ((v2, 0, 15), (v3, 0, 15), (v3, 17, 32))

def check_positions(claim, rows, reports):
    # 先固定本次要查的位置，取件期间不再遍历调用方的清单。
    rows = tuple((ref, start, end) for ref, start, end in rows)
    if len(set(rows)) != len(rows):
        raise ValueError("duplicate placement")
    reserved = {claim.ref}
    reserved.update(edge.source for edge in claim.links())
    if any(ref in reserved for ref, _, _ in rows):
        raise ValueError("report identity conflict")

    # 同一次核对中，同一份报告的同一版本只读一次。
    @cache
    def original(ref):
        return reports[ref]

    found = tuple(Evidence.extract(r, original(r), i, j) for r, i, j in rows)
    if any(item.quote != claim.text for item in found):
        raise ValueError("unexpected claim text")
    return claim, found

# 在采用时留存。复核时从原记录取回，不能用待查清单重建。
recorded = check_positions(claim, uses, texts)
for i, j, reason in (
    (17, 33, "invalid source or byte range"),
    (-15, 32, "invalid source or byte range"),
    (0, 15, "duplicate placement"),
    (17, 29, "unexpected claim text"),
):
    try:
        check_positions(claim, uses[:2] + ((v3, i, j),), texts)
    except ValueError as error:
        assert str(error) == reason
    else:
        raise AssertionError(reason)

# 按已核定的采用记录建边，保留每个位置，再合并相同关系。
adopted, placements = recorded
edges = tuple(Relation(adopted.ref, "depends", item.source) for item in placements)
try:
    impact((a,), adopted.links() + edges)
except ValueError as error:
    assert str(error) == "duplicate item"
else:
    raise AssertionError("accepted duplicate relation")

snapshot = adopted.links() + tuple(dict.fromkeys(edges))
result = impact((a,), snapshot)
assert result.edge_count == 3
assert set(result.affected) == {claim.ref, v2, v3}

# 按原记录顺序核对回读结果。这里只查询 A，三处都应列入。
review = tuple(row for row in uses if row[0] in result.affected)
assert check_positions(claim, review, texts) == recorded
assert check_positions(claim, review[:-1], texts) != recorded
swapped = ((v2, 17, 32),) + review[1:]
assert check_positions(claim, swapped, texts) != recorded
changed = {v2: texts[v2], v3: line + b"\r\n" + line}
assert check_positions(claim, review, changed) != recorded
revised = Claim(Ref("claim", "month", "2"), claim.text, (), (e,))
assert check_positions(revised, review, texts) != recorded
```

本例中，报告、主张、定义和原始笔记是不同对象。报告如果误用笔记的完整 `Ref`，从笔记查影响时，报告就会被当成起点排除。若误用主张的标识，采用关系就会变成自环。因此示例在取件前检查身份。只要完整标识不同，同名报告和笔记仍可分别核对。这个检查只约束本例中不同对象的身份，`impact` 仍支持有环的关系图。

一次核对只处理取件前确定的位置和顺序。假如只提交第一处，取件时有人补上另外两处，本次仍只核对第一处。要核对新增位置，须另外提交清单。采用关系从核定记录生成，回读时再把待查清单与原记录比对。

同一版报告的两处引用必须来自同一份正文。假设第一份副本的两句分别写五月和六月，另一份的顺序相反。如果每核对一处都重新取件，就可能从第一份取第一句、从另一份取第二句，拼出两次“五月开花。”。任何一份副本都没有写两次。

`check_positions` 每次调用按完整的 `Ref` 读取并复用该版字节。下次核对会重新读取，仍须与采用时的记录比对。如果已经发现同一版本有两份不同的正文，应保留冲突并查明原件。跨版本的一致读取由调用方保证。

这里的三处位置以报告各自的正文为准，与笔记 A 的原文区间分开。若只读到第 3 版，可以单独核对它的两处位置。此时查询全部三处，示例中的字典会因缺少第 2 版而抛出 `KeyError`。即使两版文字相同，第 2 版的位置仍待核。

把第 3 版第二处改成 `[17, 33)`，普通切片仍能读到相同的文字，`Evidence.extract` 会拒绝越界。改成 `[0, 15)` 则会重复计算第一处，须在合并关系边前识别。

逐处核对文字还会漏掉四种差异。少列第 3 版的第二处，剩下的位置仍然都有效。把第 2 版的引用移到第二处，仍能读到同一句话。只改两句之间的换行，位置和引文都不变，全件摘要却已改变。换用同文的新版主张，连报告摘要也不会变。复核时须一并比对采用时留存的 `Claim` 和各处有序的 `Evidence`。原采用清单缺失时，无法确认是否漏记或错配。原始笔记仍须另行读回，用 `verify` 核实。

若新版删掉了其中一次引用，先核实剩下的引用再构造新版的关系。只要还用到该主张，仍保留对应的依赖边。保留旧版及其原位置。若某版仅作过比较，是否使用尚不清楚，单列待核，不从关系图中缺边推断它从未使用。

## 怎样保留组合证据

例中 D 的两个位置都能定位，但只有一个来源版本。比较时分别保留摘录的身份和在判断中承担的作用，不能从一条关系边还原两个位置，也不能把两处出现当成两次独立观测。

下表是未来判断记录的验收例，现有依赖查询不负责得出这些结论。假设结论是“本年度样地甲在五月开花”，比较时要求年份、样地与事件均一致。

| 输入变化 | 预期解释 |
| --- | --- |
| 记录只写“样地甲五月开花”，未给年份 | 可定位，年度待核 |
| 另有批次表能准确绑定这条记录，并确认开花事件发生在本年度 | 记录和批次表联合支持。撤下批次表后，不能保留年度判断 |
| 批次表只对应同名样地，或只确定登记年份 | 仍缺记录对应关系或事件年份，年度待核 |
| 同一条件下另有独立观测明确称整月未开花 | 保留支持组和反对组。调换顺序、复制同源摘录都不消除分歧 |
| 新观测只记录某日未开花，或未记开花情况 | 单日观察与未记录都不能推出整月未开花 |

## 候选设计及反向检验

如果多种调用方确实需要共享判断结果，优先用独立的判断记录表达下列信息。现有 `Relation` 类型封闭，不应把新含义塞进 `related` 或改变既有遍历行为。

- 记录准确的主张版本、最小可核实内容、证据出现位置、联合依据组、适用条件与定义版本。支持与反对可以并存。对证据组的结论不自动分派给每个成员。
- 保留判断方法、版本和依据。区分仅有引用、尚未判断、判断失败及明确无依据。同源转述维持同一来源族，血缘未知时不主张相互独立。
- 调换正反依据次序后仍应看见双方。只变来源版本而不变字节也要重新核对身份。旧图没有新来源、只有普通关联、重复路径、环和缺少定义时，均要验证覆盖和未决原因。
- 权限、检索范围、持久化与最终处置由调用方负责。此库不自动检索新材料、不调用模型，也不替调用方规定业务阈值。

[接口实现](../src/knowledge_semantics/__init__.py) · [依赖查询测试](../tests/test_semantics.py) · [独立对照](../tests/test_consistency.py)
