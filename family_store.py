"""Readable family files with separate, content-addressed photographs."""
import base64
import hashlib
import json
import re
from copy import deepcopy
from pathlib import Path


def family_path(folder, title):
    stem = re.sub(r'[\\/:*?"<>|\x00-\x1f]', '_', title).strip(' .')[:60] or 'Семья'
    path = folder / (stem + '.json')
    number = 2
    while path.exists():
        path = folder / f'{stem} ({number}).json'
        number += 1
    return path


def save_image(folder, encoded):
    raw = base64.b64decode(encoded, validate=True)
    name = hashlib.sha256(raw).hexdigest() + '.jpg'
    directory = folder / 'photos'
    directory.mkdir(exist_ok=True)
    target = directory / name
    if not target.exists():
        temp = target.with_suffix('.tmp')
        temp.write_bytes(raw)
        temp.replace(target)
    return 'photos/' + name


def load_image(folder, value):
    if not value.startswith('photos/'):
        base64.b64decode(value, validate=True)
        return value
    directory = folder / 'photos'
    image = folder / value
    if image.resolve().parent != directory.resolve() or image.suffix.lower() not in ('.jpg','.jpeg','.png','.webp'):
        raise ValueError('Проверьте ссылку на фотографию')
    return base64.b64encode(image.read_bytes()).decode('ascii')


PERSON_FIELDS = (
    'name', 'first', 'patronymic', 'surname', 'maiden', 'sex', 'status', 'conjecture',
    'born', 'place', 'residence', 'died', 'death_place', 'parents',
    'bio', 'occupation', 'hobby', 'character', 'appearance', 'zodiac',
    'contact_notes', 'email', 'phone', 'address', 'social', 'other', 'family_notes',
    'events', 'stories', 'tint', 'photo', 'gallery',
)


def ordered_fields(mapping,fields):
    result = {key:mapping[key] for key in fields if key in mapping}
    result.update(mapping)
    return result


def family_document(data):
    document = ordered_fields(deepcopy(data),('title','root','people','pairs','siblings','friends'))
    people = document['people']
    for identifier,person in people.items():
        for key,value in list(person.items()):
            if key in ('first','surname','parents'):
                continue
            if (value is None or value == [] or value == {}
                    or isinstance(value,str) and not value.strip()):
                del person[key]
        people[identifier] = ordered_fields(person,PERSON_FIELDS)
    return document


def format_family_json(document):
    """Separate person cards with blank lines while keeping valid JSON."""
    from textwrap import indent

    def dump(value):
        return json.dumps(value,ensure_ascii=False,indent=2)

    sections = []
    for key,value in document.items():
        if key=='people' and value:
            cards = [indent(dump(identifier)+': '+dump(person),'    ')
                     for identifier,person in value.items()]
            sections.append('  '+dump(key)+': {\n'+',\n\n'.join(cards)+'\n  }')
        else:
            sections.append(indent(dump(key)+': '+dump(value),'  '))
    return '{\n'+',\n'.join(sections)+'\n}\n'


def save_family(path, data):
    document = family_document(data)
    for person in document['people'].values():
        if person.get('photo'):
            person['photo'] = save_image(path.parent, person['photo'])
        if person.get('gallery'):
            person['gallery'] = [save_image(path.parent, image) for image in person['gallery']]
        if 'first' in person:
            person.pop('name', None)
    temp = path.with_suffix('.tmp')
    temp.write_text(format_family_json(document), encoding='utf-8')
    temp.replace(path)


def load_family(path):
    return validate_family(path.parent,json.loads(path.read_text(encoding='utf-8-sig')))


def validate_family(folder,data):
    if not isinstance(data, dict) or not isinstance(data.get('title'), str):
        raise ValueError('Укажите название дерева в title')
    people = data['people']
    if not isinstance(people,dict) or data['root'] not in people:
        raise ValueError('Проверьте идентификатор главной персоны в root')
    for key, person in people.items():
        if not isinstance(person,dict):
            raise ValueError(f'Проверьте карточку {key}')
        if 'first' in person or 'surname' in person:
            person.setdefault('first','')
            person['name'] = ' '.join(filter(None,[person['first'],person.get('surname')])) or person.get('patronymic') or person.get('maiden')
        if not isinstance(person.get('name'),str) or not person['name'].strip():
            raise ValueError(f'Укажите имя персоны {key}')
        parents = person.setdefault('parents',[])
        if not isinstance(parents,list) or len(parents)>2 or any(i not in people or i==key for i in parents):
            raise ValueError(f'Проверьте родителей персоны {key}')
        if type(person.setdefault('sex',2)) is not int or person['sex'] not in (0,1,2):
            raise ValueError(f'Проверьте пол персоны {key}')
        for field in ('born','died'):
            if isinstance(person.get(field),int):
                person[field]=str(person[field])
        if person.get('photo'):
            person['photo']=load_image(folder,person['photo'])
        if person.get('gallery'):
            person['gallery']=[load_image(folder,image) for image in person['gallery']]
    data.setdefault('pairs',[])
    for field in ('pairs','siblings','friends'):
        pairs=data.get(field,[])
        if not isinstance(pairs,list):
            raise ValueError(f'Проверьте связи в {field}')
        for pair in pairs:
            if (not isinstance(pair,list) or len(pair)!=2 or pair[0]==pair[1]
                    or any(not isinstance(i,str) or i not in people for i in pair)):
                raise ValueError(f'Проверьте связи в {field}')
    return data


MARKDOWN_MARKER = '<!-- rodnye-family-v1'
MARKDOWN_FIELDS = {
    'status':'Статус', 'born':'Дата рождения', 'died':'Дата смерти',
    'place':'Место рождения', 'residence':'Место проживания', 'death_place':'Место смерти',
    'maiden':'Фамилия при рождении', 'occupation':'Род занятий', 'hobby':'Хобби',
    'character':'Характер', 'appearance':'Внешность', 'email':'Электронная почта',
    'phone':'Телефон', 'address':'Адрес', 'social':'Социальные сети',
    'contact_notes':'Контакты', 'other':'Другие контакты', 'family_notes':'Семейные заметки',
}


def markdown_text(value):
    text = ' '.join(str(value).split())
    return re.sub(r'([\\`*_{}\[\]<>#!|~&])',r'\\\1',text)


def write_family_markdown(path,data):
    data = family_document(data)
    people = data['people']

    def name(key):
        person = people[key]
        return markdown_text(' '.join(filter(None,[person.get('first'),person.get('patronymic'),
                                                   person.get('surname')])) or person['name'])

    lines = [f"# {markdown_text(data['title'])}", '',
             f"**Главная персона:** {name(data['root'])}", '', '## Персоны']
    partners = {key:[] for key in people}
    children = {key:[] for key in people}
    siblings = {key:[] for key in people}
    friends = {key:[] for key in people}
    for field,relations in [('siblings',siblings),('friends',friends)]:
        for left,right in data.get(field,[]):
            relations[left].append(right)
            relations[right].append(left)
    for left,right in data.get('pairs',[]):
        partners[left].append(right)
        partners[right].append(left)
    for key,person in people.items():
        for parent in person.get('parents',[]):
            children[parent].append(key)
    for key,person in people.items():
        lines.extend(['',f'### {name(key)}','',
                      '- **Пол:** '+['Мужской','Женский','Неизвестно'][person.get('sex',2)]])
        for field,label in MARKDOWN_FIELDS.items():
            if person.get(field):
                lines.append(f'- **{label}:** {markdown_text(person[field])}')
        for label,relatives in [('Родители',person.get('parents',[])),
                                ('Дети',children[key]),('Партнёры',partners[key]),
                                ('Братья и сёстры',siblings[key]),('Друзья',friends[key])]:
            if relatives:
                lines.append(f'- **{label}:** '+', '.join(map(name,relatives)))
        if person.get('bio'):
            lines.extend(['',f'#### Биография · {name(key)}',''])
            lines.extend('> '+markdown_text(line) for line in person['bio'].splitlines())
        for field,label in [('events','События'),('stories','Истории из жизни')]:
            if person.get(field):
                lines.extend(['',f'#### {label} · {name(key)}',''])
                for item in person[field]:
                    paragraphs = item.splitlines() or ['']
                    lines.append('- '+markdown_text(paragraphs[0]))
                    lines.extend('  '+markdown_text(line) if line.strip() else ''
                                 for line in paragraphs[1:])
    payload = json.dumps(data,ensure_ascii=False,separators=(',',':'))
    payload = payload.replace('<','\\u003c').replace('>','\\u003e').replace('--','\\u002d\\u002d')
    lines.extend(['',MARKDOWN_MARKER,payload,'-->',''])
    path.write_text('\n'.join(lines),encoding='utf-8')


def load_family_markdown(path):
    text = path.read_text(encoding='utf-8-sig')
    _, marker, block = text.rstrip().rpartition('\n'+MARKDOWN_MARKER+'\n')
    if not marker or not block.endswith('\n-->'):
        raise ValueError('Выберите Markdown-файл, экспортированный из «Родных»')
    return validate_family(path.parent,json.loads(block[:-4]))
