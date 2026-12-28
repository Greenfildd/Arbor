import os
os.environ['QT_QPA_PLATFORM']='offscreen'
from tempfile import TemporaryDirectory
from unittest.mock import patch
from tree import *

app=QApplication([])
with TemporaryDirectory() as tmp:
    # Exercise the standalone, light dialogs before testing theme and dialog toggles.
    preferences=QSettings(str(Path(tmp)/'preferences.ini'),QSettings.IniFormat)
    for key in ('dark_mode','inline_dialogs','highlight_main_node','transparent_panels',
                'focus_new_relative','hide_male_maiden','show_living_age','birthday_reminders'):
        preferences.setValue(key,False)
    preferences.setValue('language','ru')
    preferences.sync()
    w=Tree(tmp)
    w.show()
    app.processEvents()
    if '--preview' in sys.argv: w.grab().save('preview.png')
    assert len(w.pos)==9
    for child in ('4','5','6','8'):
        a,b=w.people[child]['parents']
        assert abs(w.pos[child][0]-(w.pos[a][0]+w.pos[b][0])/2)<0.1
    w.mode.setCurrentIndex(4)
    assert len(w.pos)==7
    w.mode.setCurrentIndex(0)
    with patch.object(w,'form',return_value=dict(name='Тест',sex=0,parents=['7'],_role='Сын')):
        w.add('6','Сын')
    assert len(w.pos)==10
    sibling=next(reversed(w.people))
    assert abs(w.pos['8'][0]+w.pos[sibling][0]-w.pos['6'][0]-w.pos['7'][0])<0.2
    other=Tree(tmp)
    assert list(other.people.values())[-1]['parents']==['6','7']
    w.undo()
    assert len(w.people)==9
    for ext in ['pdf','png','json']:
        path=tmp+'/test.'+ext
        with patch.object(QFileDialog,'getSaveFileName',return_value=(path,f'{ext.upper()} (*.{ext})')):
            w.export()
        assert Path(path).stat().st_size>500
    print('OK')

    from PyQt5.QtTest import QTest
    view=w.view
    view.resetTransform()
    card=next(c for c in w.scene.items() if isinstance(c,Card) and c.key=='5')
    view.centerOn(card)
    def move(x,y):
        point=view.mapFromScene(card.mapToScene(QPointF(x,y)))
        QTest.mouseMove(view.viewport(),point)
        app.processEvents()
        return point
    move(0,70)
    assert card.active
    if '--preview' in sys.argv:
        center=view.mapFromScene(card.scenePos())
        view.viewport().grab(QRect(center.x()-164,center.y()-60,328,320)).save('hover.png')
    for x,y,method in [(65,76,'actions'),(65,18,'add'),(65,47,'edit')]:
        move(0,70)
        pt=move(x,y)
        assert card.active and card.hot, (x,y,card.active,card.hot)
        with patch.object(w,method) as action:
            QTest.mouseClick(view.viewport(),Qt.LeftButton,pos=pt)
            app.processEvents()
            assert action.call_count==1 and action.call_args.args[0]=='5'
    move(100,55)
    assert not card.active
    print('Hover OK')

    biography = 'Детство в Риге.\nУчилась музыке.'

    def write_bio():
        dialog = app.activeModalWidget()
        field = dialog.text
        dialog.resize(900,600)
        app.processEvents()
        if '--preview' in sys.argv: dialog.grab().save('profile.png')
        assert not any(b.text()=='Проверить совпадения' for b in dialog.findChildren(QPushButton))
        assert dialog.section.count()==7
        assert not dialog.section.isTabVisible(3)
        dialog.section.setCurrentIndex(1)
        assert dialog.contact_notes.isVisible()
        dialog.contact_notes.setPlainText("Связаться по почте")
        QTest.mouseClick(dialog.section,Qt.LeftButton,pos=dialog.section.tabRect(2).center())
        assert dialog.extra['occupation'].isVisible()
        dialog.extra['occupation'].setText('Музыкант')
        for n in [1,3,4,5,6,0]:
            dialog.section.setCurrentIndex(n)
            app.processEvents()
            assert dialog.photo_row.isVisible()
            if n in (5,6) and "--preview" in sys.argv: dialog.grab().save(f"/tmp/tab{n}.png")
        assert field.isVisible()
        field.setPlainText(biography)
        next(b for b in dialog.findChildren(QPushButton) if b.text()=='Готово').click()

    def fill():
        dlg=app.activeModalWidget()
        assert isinstance(dlg,PersonDialog)
        dlg.resize(660,740)
        app.processEvents()
        if '--preview' in sys.argv: dlg.grab().save('person-preview.png')
        assert dlg.scroll.widget().layout().itemAt(0).widget()==dlg.photo_row
        assert dlg.photo.width()==dlg.photo.height()==80
        dlg.role.setCurrentText('Дочь')
        assert not hasattr(dlg,"second")
        dlg.fields['first'].setText('Вера')
        dlg.fields['surname'].setText('Орлова')
        dlg.fields['patronymic'].setText('Михайловна')
        dlg.fields['maiden'].setText('Зорина')
        dlg.sex.setCurrentIndex(2)
        assert dlg.bio_button.text()=='Дополнить'
        score=dlg.bar.value()
        QTimer.singleShot(0,write_bio)
        dlg.bio_button.click()
        assert dlg.bar.value()==score+10
        photo=QPixmap(200,120)
        photo.fill(QColor('#799ac0'))
        photo.save(tmp+'/portrait.png')
        with patch.object(QFileDialog,'getOpenFileName',return_value=(tmp+'/portrait.png','')):
            dlg.choose_photo.click()
        assert dlg.photo.icon().pixmap(80,80).size()==QSize(80,80)
        dlg.status.setCurrentText('Умер')
        assert not dlg.birth.body.isVisible()
        dlg.birth.toggle.click()
        assert dlg.birth.home.isVisible()
        dlg.birth.day.setCurrentIndex(29)
        dlg.birth.month.setCurrentIndex(2)
        dlg.birth.year.setText('2000')
        assert dlg.birth.toggle.hint.text()=='2000'
        dlg.birth.place.setText('Рига')
        dlg.birth.home.setText('Москва')
        assert not dlg.death.body.isVisible()
        dlg.death.toggle.click()
        assert dlg.death.body.isVisible() and dlg.birth.body.isVisible()
        dlg.death.kind.setCurrentIndex(1)
        dlg.death.year.setText('2020')
        dlg.death.place.setText('Казань')
        app.processEvents()
        dlg.scroll.ensureWidgetVisible(dlg.birth)
        app.processEvents()
        if '--preview' in sys.argv: dlg.grab().save('birth-preview.png')
        dlg.birth.toggle.click()
        assert not dlg.birth.body.isVisible()
        assert dlg.death.body.isVisible() and dlg.death.year.text()=="2020"
        dlg.accept()
    QTimer.singleShot(0,fill)
    w.add('6','Сын')
    record=list(Tree(tmp).people.values())[-1]
    assert record['occupation']=='Музыкант'
    assert record['born']=='29.02.2000' and record['died']=='ок. 2020'
    assert record['parents']==['6','7'] and record['sex']==2
    editor=PersonDialog(w,record)
    if "--preview" in sys.argv:
        editor.resize(660,670)
        editor.show()
        app.processEvents()
        editor.grab().save("edit-preview.png")
        editor.hide()
    assert editor.birth.toggle.isChecked() and editor.death.toggle.isChecked()
    assert not editor.photo.icon().isNull()
    assert editor.values()==record and record['bio']==biography
    assert editor.bio_button.text()=='Дополнить'
    def cancel_bio():
        dialog=app.activeModalWidget()
        field=dialog.text
        assert field.toPlainText()==biography
        field.clear()
        dialog.reject()
    QTimer.singleShot(0,cancel_bio)
    editor.bio_button.click()
    assert editor.values()['bio']==biography
    editor.birth.year.setText('1900')
    try: editor.birth.date(True)
    except ValueError: pass
    else: raise AssertionError('Invalid date')
    old=dict(name='Анна Орлова',born='в начале 1920-х',sex=1)
    assert PersonDialog(w,old).values()['born']==old['born']
    print('Person OK')

    if '--preview' in sys.argv:
        sample=PersonDialog(w,w.people['5'])
        sample.resize(660,665)
        sample.show()
        app.processEvents()
        sample.grab().save('card-preview.png')
        sample.close()
    w.load(w.path)
    w.fit()
    def click_card(key):
        point=view.mapFromScene(w.cards[key].mapToScene(QPointF(0,70)))
        QTest.mouseClick(view.viewport(),Qt.LeftButton,pos=point)
        app.processEvents()
    def lit():
        return {edge for edge,path in w.paths.items() if path.isVisible()}
    click_card('6')
    assert w.selected=='6' and lit()=={('4','6'),('5','6'),('6','7'),('6','8'),('6',next(reversed(w.people)))}
    QTest.mouseMove(view.viewport(),QPoint(15,15))
    app.processEvents()
    assert w.cards['6'].controls_visible and w.cards['6'].shape().contains(QPointF(-70,-25))
    if '--preview' in sys.argv: w.grab().save('selection.png')
    other_card=w.cards['8']
    hover=view.mapFromScene(other_card.mapToScene(QPointF(61,17)))
    QTest.mouseMove(view.viewport(),hover)
    app.processEvents()
    assert w.selected=='6' and w.cards['6'].controls_visible
    assert other_card.active and not other_card.controls_visible
    assert not other_card.hot and not other_card.toolTip()
    assert not other_card.shape().contains(QPointF(104,101))
    with patch.object(w,'actions') as menu:
        QTest.mouseClick(view.viewport(),Qt.LeftButton,pos=hover)
        app.processEvents()
        menu.assert_not_called()
    assert w.selected=='8'
    click_card('8')
    assert w.selected is None and not lit()
    click_card('8')
    assert lit()=={('6','8'),('7','8'),('6',next(reversed(w.people))),('7',next(reversed(w.people)))}
    QTest.mouseClick(view.viewport(),Qt.LeftButton,pos=QPoint(15,15))
    assert not lit() and w.selected is None
    click_card('5')
    QTest.keyClick(view,Qt.Key_Escape)
    assert not lit() and w.selected is None
    w.activateWindow()
    view.setFocus()
    app.processEvents()
    QTest.keyClick(view,Qt.Key_D)
    initial=w.selected
    assert initial==w.data['root']
    QTest.keyClick(view,Qt.Key_L)
    keyboard_target=w.selected
    assert keyboard_target!=initial
    assert w.cards[keyboard_target].controls_visible
    with patch.object(w,'add') as add, patch.object(w,'edit') as edit:
        QTest.keyClick(view,Qt.Key_Right)
        assert w.selected==keyboard_target
        QTest.keyClick(view,Qt.Key_N,Qt.ControlModifier)
        QTest.keyClick(view,Qt.Key_R,Qt.ControlModifier)
        add.assert_called_once_with(keyboard_target)
        edit.assert_called_once_with(keyboard_target)
        for key in (Qt.Key_Return,Qt.Key_Enter):
            edit.reset_mock()
            QTest.keyClick(view,key)
            edit.assert_called_once_with(keyboard_target)
    w.select_card(None)
    print('Selection OK')
    with patch.object(w,'form',return_value=None) as form:
        QTest.keyClick(view,Qt.Key_N,Qt.ControlModifier)
        orbit=w.dialog_overlay
        assert isinstance(orbit,Orbit) and orbit.hasFocus()
        assert not orbit.buttons[0].isEnabled() and not orbit.buttons[1].isEnabled()
        QTest.keyClick(orbit,Qt.Key_Escape)
        assert w.dialog_overlay is None and not form.called
        w.add('6')
        orbit=w.dialog_overlay
        previous=orbit.index
        QTest.keyClick(orbit,Qt.Key_J)
        assert orbit.index!=previous
        chosen=orbit.roles[orbit.index]
        QTest.keyClick(orbit,Qt.Key_Return)
        assert form.call_args.args[1][1][0]==chosen
        w.add('6')
        QTest.mouseClick(w.dialog_overlay.buttons[7],Qt.LeftButton)
        assert form.call_args.args[1][1][0]=='Брат' and w.dialog_overlay is None
    print('Orbit OK')
    def render_tree():
        image=QImage(900,1200,QImage.Format_RGB32)
        image.fill(Qt.white)
        painter=QPainter(image)
        w.scene.render(painter,QRectF(),w.bounds)
        painter.end()
        return image
    clean=render_tree()
    click_card('6')
    assert render_tree()==clean
    assert w.data['root']=='6'
    print('Clean export OK')
    w.resize(900,600)
    app.processEvents()
    w.depth.setCurrentIndex(1)
    assert all(y==0 for x,y in w.pos.values())
    w.depth.setCurrentIndex(0)
    w.people['5']['name']='Александра Соколова-Орлова'
    w.draw()
    app.processEvents()
    assert w.width()==900
    if '--preview' in sys.argv: w.grab().save('/tmp/compact-tree.png')
    w.view.zoom(1.2)
    assert w.zoom_label.text()==f'{w.view.transform().m11():.0%}'
    print('Layout OK')

    directory=Directory(w)
    directory.show()
    app.processEvents()
    if '--preview' in sys.argv: directory.grab().save('directory-preview.png')
    directory.query.setText('нет такого имени')
    assert directory.empty.isVisible() and not directory.show_tree.isEnabled()
    directory.query.setText('рига вера')
    assert directory.selected_key()==next(reversed(w.people))
    directory.close()
    photos=Directory(w,True)
    photos.show()
    app.processEvents()
    assert photos.table.rowCount()==1 and photos.selected_key()
    photos.close()
    def choose_person():
        dlg=app.activeModalWidget()
        dlg.query.setText('Михаил')
        dlg.open_card.click()
    with patch.object(w,'edit') as edit:
        QTimer.singleShot(0,choose_person)
        w.search()
        edit.assert_called_once_with('6')
    def check_prompt():
        dlg=app.activeModalWidget()
        if '--preview' in sys.argv: dlg.grab().save('rename-preview.png')
        dlg.reject()
    QTimer.singleShot(0,check_prompt)
    w.rename()
    QTimer.singleShot(0,lambda:app.activeModalWidget().reject())
    w.remove('5')
    assert '5' in w.people
    print('Dialogs OK')

    w.fit()
    w.select_card('6')
    start=QPoint(15,15)
    end=QPoint(90,60)
    before=w.view.mapToScene(start)
    QTest.mousePress(view.viewport(),Qt.LeftButton,pos=start)
    QApplication.sendEvent(view.viewport(),QMouseEvent(
        QEvent.MouseMove,QPointF(end),Qt.NoButton,Qt.LeftButton,Qt.NoModifier))
    QTest.mouseRelease(view.viewport(),Qt.LeftButton,pos=end)
    assert w.selected=='6' and w.view.mapToScene(start)!=before
    w.before()
    old_title=w.data['title']
    w.data['title']='Проверка отмены'
    w.save()
    w.activateWindow()
    app.processEvents()
    view.setFocus()
    QTest.keyClick(view,Qt.Key_Z,Qt.ControlModifier)
    assert w.data['title']==old_title
    print('Navigation OK')

    def change_settings():
        dlg=app.activeModalWidget()
        sidebar=dlg.findChild(QListWidget,'sections')
        stack=dlg.findChild(QStackedWidget)
        assert stack.currentIndex()==0
        if '--preview' in sys.argv:
            dlg.grab().save('settings-preview.png')
        assert [sidebar.item(i).text() for i in range(sidebar.count())]==["Главные","Семьи","Импорт / экспорт","Вид"]
        checkboxes=stack.currentWidget().findChildren(QCheckBox)
        assert len(checkboxes)==5
        highlight=next(box for box in checkboxes if 'Подсвечивать главную' in box.text())
        assert not highlight.isChecked()
        highlight.click()
        checkboxes[1].click()
        dlg.accept()
    QTimer.singleShot(0,change_settings)
    w.settings()
    assert not w.view.clear_on_background_click and w.view.fit_on_resize
    assert w.highlight_main_node and Tree(tmp).highlight_main_node
    print('Settings OK')

    inactive=w.folder/'inactive.json'
    inactive.write_text(json.dumps(dict(demo(),title='Другая семья')))
    def right_click_family():
        menu=app.activePopupWidget()
        assert isinstance(menu,ProjectMenu)
        assert not any('Переименовать' in a.text() for a in menu.actions())
        action=next(a for a in menu.actions() if a.data()==inactive)
        point=menu.actionGeometry(action).center()
        QTest.mouseClick(menu,Qt.RightButton,pos=point)
    with patch('tree.prompt',return_value=('Новое название семьи',True)):
        QTimer.singleShot(0,right_click_family)
        w.projects()
    assert json.loads(inactive.read_text())['title']=='Новое название семьи'
    assert w.path!=inactive
    print('Project menu OK')

    previous=w.path
    with patch('tree.prompt',return_value=('Новое дерево',True)),patch.object(w,'form') as form:
        with patch('tree.message') as confirm:
            w.new()
        confirm.assert_not_called()
        form.assert_not_called()
    saved=json.loads(w.path.read_text())
    assert saved['title']=='Новое дерево'
    assert len(saved['people'])==1 and saved['people'][saved['root']]['first']=='Я'
    print('New tree OK')

    def rename_from_settings():
        dlg=app.activeModalWidget()
        dlg.findChild(QListWidget,'sections').setCurrentRow(1)
        table=dlg.findChild(QTableWidget,'families')
        row=next(i for i in range(table.rowCount()) if table.item(i,0).data(Qt.UserRole)==inactive)
        table.selectRow(row)
        next(b for b in dlg.findChildren(QPushButton) if b.text()=='Переименовать').click()
        assert table.currentItem().text()=='Семья после переименования'
        if '--preview' in sys.argv:
            dlg.grab().save('settings-preview.png')
        dlg.reject()

    with patch('tree.prompt',return_value=('Семья после переименования',True)):
        QTimer.singleShot(0,rename_from_settings)
        w.settings()
    assert json.loads(inactive.read_text())['title']=='Семья после переименования'
    assert w.path!=inactive
    print('Family settings OK')

    with patch('tree.message',return_value=False):
        assert not w.delete_family(inactive,'Другая семья',w)
    assert inactive.exists()
    active=w.path
    with patch('tree.message',return_value=True):
        assert w.delete_family(inactive,'Другая семья',w)
        assert w.path==active
        assert w.delete_family(active,'Новое дерево',w)
        assert w.path!=active
        remaining=list(w.folder.glob('*.json'))
        for family in remaining:
            assert w.delete_family(family,'Семья',w)
    assert w.people[w.data['root']]['name']=='Я'
    assert len(list((w.folder/'deleted').glob('*.json')))==2+len(remaining)
    print('Delete family OK')

    w.inline_dialogs=True
    w.inline_resize=True
    outer=Directory(w)
    def switch_overlay():
        assert outer.isVisible() and not outer.isWindow()
        assert not w.view.isEnabled()
        from dialogs import DialogResizeGrip
        grip=outer.findChild(DialogResizeGrip)
        assert grip.isVisible()
        size=outer.size()
        point=QPoint(9,9)
        QTest.mousePress(grip,Qt.LeftButton,pos=point)
        QApplication.sendEvent(grip,QMouseEvent(QEvent.MouseMove,QPointF(point-QPoint(16,16)),
                               QPointF(grip.mapToGlobal(point-QPoint(16,16))),Qt.NoButton,Qt.LeftButton,Qt.NoModifier))
        QTest.mouseRelease(grip,Qt.LeftButton,pos=point)
        assert outer.width()<size.width() and outer.height()<size.height()
        if "--preview" in sys.argv:
            w.grab().save("embedded-preview.png")
        inner=RowsDialog(outer,'Внутреннее окно')
        def check_inner():
            assert inner.isVisible() and not outer.isVisible()
            assert inner.parentWidget() is w.dialog_overlay
            QTest.keyClick(inner,Qt.Key_Escape)
        QTimer.singleShot(0,check_inner)
        assert not inner.exec_()
        assert outer.isVisible()
        outer.accept()
    QTimer.singleShot(0,switch_overlay)
    assert outer.exec_()
    assert w.dialog_overlay is None and w.view.isEnabled()
    print('Embedded windows OK')

    sample=family_path(w.folder,'Пример семьи')
    legacy=demo()
    legacy['people']['0']['photo']=base64.b64encode(b'photo').decode()
    legacy['people']['0']['gallery']=[legacy['people']['0']['photo']]
    sample.write_text(json.dumps(legacy))
    save_family(sample,load_family(sample))
    assert load_family(sample)==legacy
    raw=json.loads(sample.read_text())
    assert raw['people']['0']['photo'].startswith('photos/')
    raw['people']['0']['name']='Иван Петров'
    sample.write_text(json.dumps(raw))
    assert load_family(sample)['people']['0']['name']=='Иван Петров'
    print('Storage OK')

    exported=Path(tmp)/'exported-copy'
    expected=deepcopy(w.data)
    expected['people'][expected['root']].update(photo=base64.b64encode(b'photo').decode(),
                                               bio='  \n', occupation='', stories=[])
    w.data=expected
    with patch('tree.message'),patch('tree.choose_file',return_value=(str(exported),'JSON (*.json)')):
        w.export_json(w)
    source=exported.with_suffix('.json')
    for blank in ('bio','occupation','stories'):
        assert blank not in json.loads(source.read_text())['people'][expected['root']]
    assert load_family(source)['people'][expected['root']]['photo']==expected['people'][expected['root']]['photo']
    previous=w.path
    with patch('tree.message'),patch('tree.choose_file',return_value=(str(source),'JSON (*.json)')):
        assert w.import_json(w)
    assert w.path!=previous and w.path!=source
    assert w.data['title']==expected['title']
    assert w.people[w.data['root']]['photo']==expected['people'][expected['root']]['photo']
    print('JSON transfer OK')

    markdown=Path(tmp)/'family.md'
    person=w.people[w.data['root']]
    person.update(bio='Первая строка\n<!-- заметка -->',gallery=[person['photo']])
    person['stories']=['Первая история']
    person.update(hobby='  ',character='',events=[])
    original=family_document(w.data)
    w.save()
    assert 'hobby' not in json.loads(w.path.read_text())['people'][w.data['root']]
    with patch('tree.message'),patch('tree.choose_file',return_value=(str(markdown),'Markdown (*.md)')):
        w.export_json(w,markdown=True)
        assert '#### Истории из жизни · Я\n\n- Первая история' in markdown.read_text(encoding='utf-8')
        assert 'Хобби' not in markdown.read_text(encoding='utf-8')
        assert w.import_json(w,markdown=True)
    assert w.data==original
    print('Markdown transfer OK')

    formatted = format_family_json(family_document(legacy))
    assert json.loads(formatted)==legacy
    assert formatted.index('"title"')<formatted.index('"root"')<formatted.index('"people"')
    assert '},\n\n    "1": {' in formatted
    assert list(json.loads(formatted)['people']['0'])[:4]==['name','sex','born','parents']
    print('Readable JSON OK')

    w.toggle_theme()
    assert w.dark_mode and '#242031' in w.styleSheet()
    def check_transfer_tabs():
        dlg=app.activeModalWidget()
        tabs=dlg.findChild(QTabWidget,'transferTabs')
        assert [tabs.tabText(i) for i in range(tabs.count())]==['Импорт','Экспорт']
        dlg.findChild(QListWidget,'sections').setCurrentRow(2)
        tabs.setCurrentIndex(1)
        assert any('PDF или PNG' in button.text()
                   for button in tabs.currentWidget().findChildren(QPushButton))
        dlg.reject()
    w.inline_dialogs=False
    QTimer.singleShot(0,check_transfer_tabs)
    w.settings()
    w.toggle_theme()
    assert not w.dark_mode and 'background:white' in w.styleSheet()
    print('Theme and transfer tabs OK')

    w.toggle_theme()
    def verify_dark_dialog():
        dlg=app.activeModalWidget()
        assert '#242031' in dlg.styleSheet()
        if '--preview' in sys.argv:
            dlg.grab().save('/tmp/rodnye-dark-'+type(dlg).__name__+'.png')
        dlg.reject()

    for open_dialog in [
        lambda:w.form(w.people[w.data['root']]),
        w.settings,
        w.search,
        lambda:choose_file(w,'Выбрать файл',tmp,'JSON (*.json)'),
    ]:
        QTimer.singleShot(0,verify_dark_dialog)
        open_dialog()
    w.inline_dialogs=True
    panel=RowsDialog(w,'Тёмное встроенное окно')
    def verify_dark_panel():
        assert '#242031' in panel.styleSheet()
        assert panel.parentWidget() is w.dialog_overlay
        panel.reject()
    QTimer.singleShot(0,verify_dark_panel)
    panel.exec_()
    print('Dark dialogs OK')

    branch_file=family_path(w.folder,'Проверка веток')
    save_family(branch_file,demo())
    w.load(branch_file)
    assert w.cards['6'].hit(QPointF(-61,17)) is None
    w.inline_dialogs=False
    def choose_relationship():
        dlg=next(d for d in app.topLevelWidgets() if isinstance(d,RowsDialog) and d.isVisible() and d.windowTitle().startswith('Редактировать связи'))
        more=next(b for b in dlg.findChildren(QPushButton)
                  if b.accessibleName()=='Действия · '+w.people['7']['name'])
        next(action for action in more.menu().actions() if action.text()=='Удалить связь').trigger()
        next(b for b in dlg.findChildren(QPushButton) if b.text()=='Сохранить').click()
    QTimer.singleShot(30,choose_relationship)
    w.edit_links('8')
    assert w.people['8']['parents']==['6']
    def set_root():
        dlg=next(d for d in app.topLevelWidgets() if isinstance(d,RowsDialog) and d.isVisible() and d.windowTitle().startswith('Главная персона'))
        selector=dlg.findChild(QComboBox)
        selector.setCurrentIndex(selector.findData('8'))
        dlg.accept()
    QTimer.singleShot(30,set_root)
    w.choose_root(branch_file,w)
    assert load_family(branch_file)['root']=='8'
    print('Card actions, relationships and root OK')
