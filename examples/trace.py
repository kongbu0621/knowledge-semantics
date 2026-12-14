from knowledge_semantics import Claim, Definition, Evidence, Ref, impact

original = "观察记录\r\n五月开花".encode()
source = Ref("notes", "plant", "2")
excerpt = Evidence.extract(source, original, len("观察记录\r\n".encode()), len(original))
term = Definition(Ref("garden", "flowering", "1"), "第一朵开放", ("室外观测",))
claim = Claim(Ref("report", "a", "1"), "五月开花", (term,), (excerpt,))
excerpt.verify(source, original)
print(claim.text, impact((term.ref,), claim.links()))
