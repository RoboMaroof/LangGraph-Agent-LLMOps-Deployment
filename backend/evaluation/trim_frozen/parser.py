"""Preserve the original scope rules, including the H17 limitation."""
import re

FIELDS = [('centre', r'centre|center'), ('outboard', r'outboard|outer end'),
          ('colour', r'colour|color|texture'), ('polymer grade', r'polymer'),
          ('rib wall thickness', r'\bribs?\b'), ('retaining clips', r'\bclips?\b'), ('gloss', r'gloss')]


def original(q, docs):
    products = set(re.findall(r'\b(?:PX21|RX42)\b', q.upper()))
    variants = set(re.findall(r'\b(?:base|sport)\b', q.lower()))
    if re.search(r'\b(?:both|two)\b.*\bvariants\b', q, re.I):
        variants = {'base','sport'}
    revs = set(re.findall(r'\b[A-C]\b', q))
    if re.search(r'\b(current|latest)\b', q, re.I):
        revs.update(d.revision for d in docs if d.product in products and
                    d.variant in variants and d.status == 'current')
    if len(products)!=1 or not variants or not revs:
        raise ValueError('Unresolved scope: '+q)
    fields = [name for name, pattern in FIELDS if re.search(pattern,q,re.I)]
    scopes = sorted({(d.product,d.variant,d.revision) for d in docs if
                     d.product in products and d.variant in variants and d.revision in revs})
    if not scopes:
        raise ValueError('No matching specification')
    return scopes,fields

MARK = r'\b(?:rev(?:ision)?s?|issues?)\.?\s+'
LETTER = r'([a-z])\b'
RANGE = re.compile(r'\b(?:from\s+)?(?:'+MARK+r')?'+LETTER+
                   r'\s+through\s+(?:'+MARK+r')?'+LETTER, re.I)
LABEL = re.compile('('+MARK+')'+LETTER, re.I)
CONT = re.compile(r'\s*(?:,\s*(?:and\s+)?|\s+(?:to|and|versus|vs)\s+)(?:'+MARK+r')?'+LETTER,re.I)


def normalized(q):
    def valid(x):
        if x.upper() not in ('A','B','C'):
            raise ValueError('Unresolved scope: unknown revision')
        return x.upper()

    def expand(m):
        a,b = map(valid,m.groups())
        step = 1 if a<=b else -1
        return 'revisions '+' '.join(chr(i) for i in range(ord(a),ord(b)+step,step))

    q = RANGE.sub(expand,q)
    chars = list(q)
    for m in LABEL.finditer(q):
        chars[m.start(2)] = valid(m[2])
        i = m.end()
        while (n := CONT.match(q,i)):
            chars[n.start(1)] = valid(n[1])
            i = n.end()
    return ''.join(chars)


def revised(q,docs):
    # Scope is a set for retrieval. Do not infer answer direction from its order.
    return original(normalized(q),docs)

ALIASES={
    'centre':r'middle|midpoint',
    'outboard':r'far end',
    'colour':r'shade|colorway',
    'polymer grade':r'resin',
    'rib wall thickness':r'(?:rear )?reinforc(?:ing|ement) walls?',
    'retaining clips':r'retainers?|fasteners?',
    'gloss':r'sheen|shiny',
}

def expanded(q,docs):
    scopes,fields=revised(q,docs)
    extra={key for key,pattern in ALIASES.items()
           if re.search(r'\b(?:'+pattern+r')\b',q,re.I)}
    return scopes,[key for key,_ in FIELDS if key in fields or key in extra]
