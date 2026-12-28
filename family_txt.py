"""Editable, UTF-8 family notes. The first person is the root."""
import re
from collections import Counter
from textwrap import dedent

from family_store import MARKDOWN_FIELDS, validate_family

FIELDS = {**MARKDOWN_FIELDS, 'first':'Имя', 'surname':'Фамилия', 'patronymic':'Отчество'}
SECTIONS = {'факты':'stories', 'истории':'stories', 'события':'events'}
SEX = ('М', 'Ж', 'Неизвестно')
LINKS = {'pairs':('Партнёр','Партнёрша','Пара'),
         'siblings':('Брат','Сестра','Брат/сестра'),
         'friends':('Друг','Подруга','Дружба')}
PARENTS = ('Отец','Мать','Родитель')
CHILDREN = ('Сын','Дочь','Ребёнок')


def write_family_txt(path, data):
    people=data['people']
    counts=Counter(p['name'].casefold() for p in people.values())
    names={k:p['name']+(f' [#{n}]' if counts[p['name'].casefold()]>1 else '')
           for n,(k,p) in enumerate(people.items(),1)}
    lines=['Семья: '+data['title']]
    for key in sorted(people,key=lambda k:k!=data['root']):
        p=people[key]
        lines.extend(['',names[key]+':','    Информация:', '        Пол: '+SEX[p['sex']]])
        for field,label in FIELDS.items():
            value=p.get(field)
            if value:
                lines.append('        '+label+': '+value.replace('\n','\n            | '))
        if p.get('conjecture'):
            lines.append('        Догадка: да')
        if p.get('events_manual_order'):
            lines.append('        Порядок событий: вручную')
        if p.get('bio'):
            lines.append('    Биография:')
            lines.extend('        | '+line for line in p['bio'].split('\n'))
        for field,label in [('stories','Факты'),('events','События')]:
            if p.get(field):
                lines.append('    '+label+':')
                for n,value in enumerate(p[field],1):
                    lines.append(f'        {n}. '+value.replace('\n','\n            | '))
        relatives=[]
        for other in p['parents']:
            relatives.append((PARENTS,other))
        for other,child in people.items():
            if key in child['parents']:
                relatives.append((CHILDREN,other))
        for field,roles in LINKS.items():
            for a,b in data.get(field,[]):
                if key in (a,b):
                    relatives.append((roles,b if a==key else a))
        if relatives:
            lines.append('    Родственники:')
            for roles,other in relatives:
                lines.append('        '+roles[people[other]['sex']]+': '+names[other])
    path.write_text('\n'.join(lines)+'\n',encoding='utf-8')


def load_family_txt(path):
    text=dedent(path.read_text(encoding='utf-8-sig').expandtabs(4))
    people={}
    ids={}
    data={'title':path.stem,'people':people,'pairs':[]}
    fields={label.casefold():key for key,label in FIELDS.items()}
    fields.update({'год рождения':'born','год смерти':'died','профессия':'occupation','проффесия':'occupation'})
    roles={role.casefold():(field,sex) for field,labels in
           [('parents',PARENTS),('children',CHILDREN),*LINKS.items()]
           for sex,role in enumerate(labels)}
    roles.update({'мама':('parents',1),'папа':('parents',0),'жена':('pairs',1),'муж':('pairs',0)})

    def person(name,sex=2):
        token=name.strip().casefold()
        if token not in ids:
            key=str(len(ids)+1)
            ids[token]=key
            people[key]={'name':re.sub(r' \[#\d+\]$','',name.strip()),'sex':sex,'parents':[]}
        key=ids[token]
        if people[key]['sex']==2:
            people[key]['sex']=sex
        return key

    def link(owner,other,field):
        if owner==other:
            raise ValueError('Совпали имена родственников. Различите их пометками [#1] и [#2].')
        if field in ('parents','children'):
            child,parent=(owner,other) if field=='parents' else (other,owner)
            stack=[parent]
            visited=set()
            while stack:
                ancestor=stack.pop()
                if ancestor==child:
                    raise ValueError('Цикл родства. Уточните имена однофамильцев с помощью [#1] и [#2].')
                if ancestor not in visited:
                    visited.add(ancestor)
                    stack.extend(people[ancestor]['parents'])
            if parent not in people[child]['parents']:
                people[child]['parents'].append(parent)
        else:
            pairs=data.setdefault(field,[])
            if [owner,other] not in pairs and [other,owner] not in pairs:
                pairs.append([owner,other])

    owner=None
    section=None
    group=None
    previous=None
    for raw in text.splitlines():
        line=raw.strip()
        if not line:
            continue
        indent=len(raw)-len(raw.lstrip())
        label,sep,value=line.partition(':')
        label=label.strip().casefold()
        value=value.strip()
        if owner is None and label=='семья' and value:
            data['title']=value
            continue
        if not indent and label not in roles and line.endswith(':') and label not in (*SECTIONS,'информация','биография','родственники','братья','сестры','сёстры'):
            name=line[:-1].strip()
            name=re.sub(r'^(?:бабушка|дедушка|мать|отец)\s*\((.+)\)$',r'\1',name,flags=re.I)
            name=re.sub(r'\s+\((?:отец|мать|брат|сестра) .+\)$','',name,flags=re.I)
            owner=current=person(name)
            data.setdefault('root',owner)
            section=group=previous=None
            relative_indent=-1
            continue
        if owner is None:
            raise ValueError('Начните запись с имени и двоеточия, например «Иван Орлов:».')
        if line.startswith('|') and previous:
            dest,field=previous
            dest[field]+='\n'+line[1:].lstrip()
            continue
        if indent<=relative_indent and section=='relatives':
            current=owner
        if label=='родственники' and sep:
            section='relatives'
            current=owner
            group=None
            continue
        if label in SECTIONS and sep:
            section=SECTIONS[label]
            current=owner
            continue
        if label=='биография' and sep:
            section='bio'
            current=owner
            previous=None
            continue
        if label=='информация' and sep and section in ('stories','events','bio'):
            section=None
        if section=='relatives' and label in ('братья','сестры','сёстры') and sep:
            group=('брат' if label=='братья' else 'сестра',indent)
            continue
        if section=='relatives' and label in ('бабушка','дедушка','дядя','тётя','тетя') and value:
            current=person(value,1 if label in ('бабушка','тётя','тетя') else 0)
            relative_indent=indent
            group=None
            card=people[owner]
            card['family_notes']=(card.get('family_notes','')+'\n'+line).strip()
            continue
        if section=='relatives' and sep and (label in roles or (group and indent>group[1] and label not in fields and label!='информация')):
            if label in roles:
                group=None
                name=value
                note=''
            else:
                name=line.partition(':')[0].strip()
                label=group[0]
                note=value
            if not name:
                continue
            field,sex=roles[label]
            current=person(name,sex)
            link(owner,current,field)
            relative_indent=indent
            if note:
                year=re.match(r'^(\d{4})\b',note)
                if year:
                    people[current]['born']=year[1]
                people[current]['bio']=note
            continue
        p=people[current]
        if section in ('stories','events'):
            entries=p.setdefault(section,[])
            entries.append(re.sub(r'^\d+[.)]\s*','',line))
            previous=(entries,len(entries)-1)
            continue
        if label=='информация' and sep:
            if not value:
                continue
            line=value
        elif label in fields and sep:
            p[fields[label]]=value
            previous=(p,fields[label])
            continue
        elif label=='пол' and value in SEX:
            p['sex']=SEX.index(value)
            continue
        elif label in ('догадка','порядок событий'):
            p['conjecture' if label=='догадка' else 'events_manual_order']=value.casefold() in ('да','вручную')
            continue
        elif section=='relatives' and label in ('бабушка','дедушка','дядя','тётя','тетя'):
            current=owner
            p=people[owner]
            relative_indent=indent
        if section=='bio' and line.startswith('|'):
            line=line[1:].lstrip()
        p['bio']=(p['bio']+'\n' if 'bio' in p else '')+line
        previous=(p,'bio')
    if not people:
        raise ValueError('В файле нет записей о людях.')
    return validate_family(path.parent,data)
