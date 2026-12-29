#include "glass.h"
#include "controls.h"
#include "settings.h"
#include "appearance.h"
#include "monitor.h"
#include "planner.h"
#include <QtWidgets>
#include <QSerialPortInfo>

// 上位机主窗口：展示电脑状态和 QQ 音乐，并管理开发板连接与外观设置。
// 程序支持 --tray 参数，登录自启时只驻留托盘。
class Window final : public QWidget {
public:
    Monitor worker;
    QJsonObject device;
    QSystemTrayIcon tray;
    QMenu menu;
    QSettings prefs{"LabDesk", "Desktop"};
    bool playing = false;
    // 从托盘或第二次启动时恢复并激活主窗口。
    void restore() {
        showNormal();
        raise();
        activateWindow();
    }
    // 最小化时隐藏到托盘，避免任务栏残留窗口。
    void changeEvent(QEvent *e) override {
        QWidget::changeEvent(e);
        if (e->type() == QEvent::WindowStateChange && isMinimized() && tray.isVisible())
            QTimer::singleShot(0, this, [this] {
                if (isMinimized())
                    hide();
            });
    }
    // 关闭窗口只隐藏，真正退出需要托盘菜单的“退出 LabDesk”。
    void closeEvent(QCloseEvent *e) override {
        if (tray.isVisible()) {
            hide();
            e->ignore();
        } else
            qApp->quit();
    }
    QPixmap wallpaper;
    void paintEvent(QPaintEvent *) override {
        if(wallpaper.size()!=size())wallpaper=landscape(size());
        QPainter p(this);
        p.drawPixmap(0,0,wallpaper);
    }
    Window() {
        setWindowTitle("LabDesk  ·  实验室终端");
        resize(1000,700);

        const QIcon logo = QApplication::windowIcon();
        setWindowIcon(logo);

        // 托盘菜单：打开主窗口或退出整个采集程序。
        tray.setIcon(logo);
        tray.setToolTip("LabDesk");
        menu.addAction("打开主界面", this, &Window::restore);
        menu.addSeparator();
        menu.addAction("退出 LabDesk", qApp, &QApplication::quit);
        menu.setStyleSheet("QMenu{background:#ffffff;color:#222228;padding:6px;border:1px solid #e5e8ee} "
                           "QMenu::item{padding:9px 24px} QMenu::item:selected{background:#e5e8ee;border-radius:6px}");
        tray.setContextMenu(&menu);
        connect(&tray, &QSystemTrayIcon::activated, this, [this](auto r) {
            if (r == QSystemTrayIcon::DoubleClick || r == QSystemTrayIcon::Trigger)
                restore();
        });
        if (QSystemTrayIcon::isSystemTrayAvailable())
            tray.show();

        // 全局样式表：浅色卡片布局，按钮使用圆角胶囊样式。
        setStyleSheet(R"(
            QWidget {background:transparent;color:#162540;font:14px 'Microsoft YaHei UI'}
            QDialog,QMenu,QComboBox QAbstractItemView {background:#f6f9ff}
            QLineEdit,QDateEdit,QComboBox,QSpinBox {background:white;border:1px solid #d9e5f6;border-radius:10px;padding:6px}
            QFrame#panel,QFrame#hero,QFrame#rail {background:rgba(255,255,255,183);border:1px solid rgba(255,255,255,220);border-radius:22px}
            QFrame#hero{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 rgba(255,255,255,160),stop:1 rgba(255,255,255,55))}
            QFrame#rail{background:rgba(245,250,255,106);border-radius:25px}
            QPushButton#nav,QPushButton#settings{background:transparent;color:#203753;text-align:left;padding:12px;border-radius:15px}
            QPushButton#nav:hover,QPushButton#settings:hover{background:rgba(255,255,255,125)}
            QPushButton#nav:checked,QPushButton#settings:checked{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #379fff,stop:1 #0762f3);color:white}
            QPushButton#port{background:rgba(255,255,255,155);border:1px solid white;color:#15355b}
            QTabWidget::pane{border:0;background:transparent}
            QLabel,QCheckBox {background:transparent}
            QPushButton {background:#f3f4f7;border:0;border-radius:22px;font-weight:600}
            QPushButton:hover {background:#e5e7ec}
            QPushButton:pressed {background:#d6d9e0}
            QPushButton#primary {background:#1d1d1f;border-radius:27px}
            QPushButton#primary:hover {background:#39393e}
            QPushButton#primary:pressed {background:#55555a}
            QPushButton#primary:disabled {background:#e6e6eb}
            QPushButton#port{padding:8px 15px;border-radius:17px;font-size:14px}
            QPushButton#port:hover{background:white}
            QPushButton#library {background:#0071e3;color:white;padding:10px 19px;border-radius:19px;font-size:14px}
            QPushButton#library:hover {background:#147ce5}
            QPushButton#library:disabled {background:#e6e6eb;color:#8c8c92}
            QPushButton#appearance {background:#e5efff;color:#005fc4;padding:10px 15px;border-radius:19px;font-size:14px}
            QPushButton#appearance:hover {background:#d6e8ff}
            QProgressBar {background:#ededf1;border:0;border-radius:3px}
            QProgressBar::chunk {background:#007aff;border-radius:3px}
        )");
        auto shell=new QHBoxLayout(this);
        shell->setContentsMargins(13,13,23,13);shell->setSpacing(23);
        auto side=glassCard(shell,0,"rail");
        side->parentWidget()->setFixedWidth(198);
        side->setContentsMargins(12,20,12,15);
        auto root=new QVBoxLayout;
        shell->addLayout(root,1);
        root->setSpacing(12);
        // 布局辅助函数：panel=true 时给整行加白色圆角背景。
        auto row = [&](bool panel = false) {
            auto r = new QHBoxLayout;
            r->setSpacing(12);
            if (panel) {
                auto frame = new QFrame;
                frame->setObjectName("panel");
                frame->setLayout(r);
                r->setContentsMargins(20, 20, 20, 20);
                root->addWidget(frame);
            } else
                root->addLayout(r);
            return r;
        };
        // 标签和按钮的创建函数，减少重复的样式代码。
        auto label = [](QBoxLayout *r, QString text, int size = 15, QString color = "#666671") {
            auto l = new QLabel(text);
            l->setTextFormat(Qt::PlainText);
            l->setStyleSheet(
                QString("font-size:%1px;color:%2;font-weight:%3").arg(size).arg(color).arg(size >= 20 ? 700 : 400));
            r->addWidget(l);
            return l;
        };
        auto button = [this](QBoxLayout *r, QString text, auto fn) {
            auto b = new QPushButton(text);
            r->addWidget(b);
            connect(b, &QPushButton::clicked, this, fn);
            return b;
        };
        // 顶部栏：图标、标题、连接状态和“设备设置”入口。
        auto logoRow=new QHBoxLayout;
        side->addLayout(logoRow);logoRow->setContentsMargins(8,0,0,22);
        auto mark=new QLabel;mark->setPixmap(logo.pixmap(QSize(36,36),devicePixelRatioF()));
        logoRow->addWidget(mark);label(logoRow,"LabDesk",23,"#112743");logoRow->addStretch();
        label(side,"   工作台",12,"#475b78");
        auto header=row();
        header->setContentsMargins(0,12,0,10);
        auto pageTitle=label(header,"概览与音乐",25,"#122442");
        header->addStretch();
        auto studio=button(header,"开发终端",[this]{
            auto dir=QCoreApplication::applicationDirPath()+"/Studio";
            if(!QProcess::startDetached(dir+"/LabDeskStudio.exe",QStringList{},dir))
                QMessageBox::warning(this,"开发终端","未找到独立的 Studio/LabDeskStudio.exe");
        });
        studio->setObjectName("port");
        studio->setIcon(glyph(0xe756));
        auto status = new QPushButton("正在连接…  ﹀");
        status->setObjectName("port");
        status->setCursor(Qt::PointingHandCursor);
        status->setToolTip("点击切换蓝牙串口");
        header->addWidget(status);
        auto settings = new DeviceSettings(this, worker);
        connect(&worker, &Monitor::preferences, this, [this](QJsonObject answer, bool) { device = answer; });
        // 点击状态按钮弹出蓝牙串口列表，选择后写入 config/bluetooth.txt。
        connect(status, &QPushButton::clicked, this, [this, status] {
            QMenu ports(this);
            ports.setStyleSheet(menu.styleSheet());
            ports.addSection("蓝牙串口");
            QString current = config("bluetooth.txt");
            for (const auto &port : QSerialPortInfo::availablePorts()) {
                if(!Monitor::bluetoothPort(port))continue;
                auto option = ports.addAction(port.portName() + "    " + port.description().left(32));
                option->setData(port.portName());
                option->setCheckable(true);
                option->setChecked(port.portName() == current);
            }
            if (ports.actions().size() == 1)
                ports.addAction("未发现串口")->setEnabled(false);
            auto option = ports.exec(
                status->mapToGlobal(QPoint(status->width() - ports.sizeHint().width(), status->height() + 6)));
            if (!option || option->data().toString() == current)
                return;
            auto name = option->data().toByteArray();
            QSaveFile f(configDir() + "bluetooth.txt");
            if (!f.open(QIODevice::WriteOnly) || f.write(name) != name.size() || !f.commit())
                QMessageBox::warning(this, "蓝牙", "串口设置保存失败");
            else
                status->setText("正在连接 " + QString::fromLatin1(name));
        });
        // 监控区四列：CPU、内存、GPU、显卡温度。
        auto host=root;
        auto tabs=new QTabWidget;
        tabs->tabBar()->hide();
        auto overview=new QWidget;
        tabs->addTab(overview,"概览与音乐");
        host->addWidget(tabs,1);
        auto planner=new Planner(worker,tabs,this,header);
        tabs->addTab(settings,"设备设置");
        auto nav=new QButtonGroup(this);
        const ushort codes[]={0xe80f,0xe787,0xe916,0xe713};
        for(int i=0;i<4;++i){
            auto b=button(side,"  "+tabs->tabText(i),[tabs,i]{tabs->setCurrentIndex(i);});
            b->setObjectName(i==3?"settings":"nav");
            b->setCheckable(true);nav->addButton(b,i);
            b->setIconSize(QSize(21,21));b->setCursor(Qt::PointingHandCursor);
            auto code=codes[i];
            b->setIcon(glyph(code));
            connect(b,&QPushButton::toggled,b,[b,code](bool on){b->setIcon(glyph(code,on?QColor(Qt::white):QColor("#213b60")));});
        }
        nav->button(0)->setChecked(true);
        connect(tabs,&QTabWidget::currentChanged,this,[=](int i){
            nav->button(i)->setChecked(true);
            pageTitle->setText(tabs->tabText(i));
            if(i==3)settings->openWith(device);
        });
        side->addSpacing(28);
        label(side,"   快捷入口",12,"#485a76");
        root=new QVBoxLayout(overview);
        root->setContentsMargins(0,0,0,10);root->setSpacing(16);
        auto hostCard=glassCard(root);
        auto caption=new QHBoxLayout;hostCard->addLayout(caption);
        label(caption,"电脑状态",18,"#172944");caption->addStretch();
        auto speed=label(caption,"网络采样中",13,"#405a79");
        auto metrics=new QHBoxLayout;hostCard->addLayout(metrics);
        metrics->setSpacing(22);
        QList<QLabel *> numbers;
        QList<QProgressBar *> bars;
        for (auto name : {"CPU", "内存", "GPU", "显卡温度"}) {
            auto col = new QVBoxLayout;
            metrics->addLayout(col, 1);
            label(col, name);
            numbers << label(col, "—", 25, "#1d1d1f");
            auto bar = new QProgressBar;
            bar->setTextVisible(false);
            bar->setFixedHeight(6);
            bar->setRange(0, 100);
            col->addWidget(bar);
            bar->setStyleSheet("QProgressBar::chunk{border-radius:3px;background:"+QStringList{"#087bff","#8369ed","#19b989","#ff9b31"}[bars.size()]+"}");
            bars << bar;
        }
        // 音乐区顶部的同步开关；关闭后不再采集和发送歌曲信息。
        auto band = row();
        label(band, "QQ 音乐", 19, "#1d1d1f");
        band->addStretch();
        auto share = new MusicSwitch;
        band->addWidget(share);
        worker.share = prefs.value("music", true).toBool();
        share->setChecked(worker.share);
        connect(share, &QCheckBox::toggled, this, [this](bool value) {
            worker.share = value;
            prefs.setValue("music", value);
        });
        auto music=glassCard(root,0,"music");
        auto player=new QHBoxLayout;music->addLayout(player);
        auto albumCard=music->parentWidget();
        albumCard->setStyleSheet("QFrame#music{background:rgba(27,51,96,213);border:1px solid #c9ddff;border-radius:23px}");
        music->setContentsMargins(26,24,26,24);
        player->setSpacing(22);
        auto cover = new Album;
        cover->setFixedSize(185,185);player->addWidget(cover);
        auto info = new QVBoxLayout;
        player->addLayout(info, 1);
        auto state=label(info,"QQ 音乐",13,"#bfd8ff");
        auto title=label(info,"等待同步",25,"#ffffff"),artist=label(info,"在电脑打开 QQ 音乐",15,"#e1eafa");
        for (auto l : {title, artist})
            l->setSizePolicy(QSizePolicy::Ignored, QSizePolicy::Preferred);
        auto actions = new QHBoxLayout;
        actions->setSpacing(12);
        info->addLayout(actions);
        auto back = button(actions, "上一首", [this] { worker.send("prev"); });
        auto toggle = button(actions, "播放", [this] { worker.send(playing ? "pause" : "play"); });
        toggle->setObjectName("primary");
        auto next = button(actions, "下一首", [this] { worker.send("next"); });
        for (auto b : {back, toggle, next}) {
            setControl(b, b->text());
            b->setEnabled(false);
        }
        actions->addStretch();
        // 音量按钮模拟 Windows 的音量减/加媒体键。
        auto volume = [](BYTE key) {
            keybd_event(key, 0, 0, 0);
            keybd_event(key, 0, KEYEVENTF_KEYUP, 0);
        };
        for (auto b : {button(actions, "音量 −", [=] { volume(VK_VOLUME_DOWN); }),
                       button(actions, "音量 ＋", [=] { volume(VK_VOLUME_UP); })}) {
            setControl(b, b->text());
            b->setToolTip("Windows " + b->accessibleName());
        }
        auto quick=glassCard(root);
        auto line=new QHBoxLayout;quick->addLayout(line);
        line->addWidget(planner->compact,1);
        button(line,"查看计时  ›",[tabs]{tabs->setCurrentIndex(2);})->setObjectName("appearance");
        root->addStretch();
        auto art=new AppearanceDialog(this);
        auto appearance=button(side,"  外观与宠物",[art]{art->start();});
        auto library=button(side,"  元器件管理  ↗",[]{QDesktopServices::openUrl(QUrl("http://"+boardHost()+":8765/"));});
        for(auto b:{appearance,library}){
            b->setObjectName("nav");b->setIcon(glyph(b==library?0xe7b8:0xe790));
            b->setIconSize(QSize(21,21));b->setCursor(Qt::PointingHandCursor);
        }
        auto sendButton=button(side,"  资料投送",[this]{
            auto path=QFileDialog::getOpenFileName(this,"投送到实验工作台",{},"资料 (*.pdf *.jpg *.jpeg *.png *.txt *.md *.markdown)");
            if(!path.isEmpty())worker.transfer(path);
        });
        sendButton->setObjectName("nav");
        sendButton->setIcon(glyph(0xe898));
        auto scenes=new GlassCombo;
        scenes->setObjectName("sceneChoice");
        scenes->addItems({"工作","实验","休息","睡眠"});
        scenes->setToolTip("切换板端场景");
        scenes->setMinimumHeight(34);
        scenes->setStyleSheet(scenes->styleSheet()+
            "QComboBox{background:rgba(255,255,255,165);color:#183654;font-weight:600;"
            "border:1px solid #e2eeff;border-radius:11px;padding:6px 30px 6px 12px;}"
            "QComboBox:hover,QComboBox:focus,QComboBox:on{background:#f7fbff;border-color:#75afff;}");
        side->addWidget(scenes);
        connect(scenes,&QComboBox::textActivated,this,[this](QString name){worker.switchScene(name);});
        connect(&worker,&Monitor::preferences,this,[scenes](QJsonObject obj,bool){
            if(obj.contains("scene"))scenes->setCurrentText(obj["scene"].toString());
        });
        auto progress=new QPushButton;
        side->addWidget(progress);
        progress->setStyleSheet("QPushButton{font-size:12px;padding:2px;color:#16589d;background:rgba(255,255,255,130);border-radius:7px;min-height:24px;}");
        progress->hide();
        connect(progress,&QPushButton::clicked,this,[this]{
            if(QMessageBox::question(this,"资料投送","取消当前传输？")==QMessageBox::Yes)worker.transfer({});
        });
        connect(&worker,&Monitor::progress,this,[=](QString message,bool active){
            sendButton->setEnabled(!active);
            progress->setVisible(!message.isEmpty());
            progress->setEnabled(active);
            progress->setToolTip(message+(active?" · 点击取消":""));
            progress->setText(progress->fontMetrics().elidedText(message,Qt::ElideRight,148));
        });
        side->addStretch();
        auto foot=glassCard(side);
        foot->setContentsMargins(12,13,8,13);
        label(foot,"RK3566",15,"#182643");label(foot,"labdesk.local",13,"#435876");
        foot->addWidget(planner->syncStatus());
        // 后台线程每次采样/收到歌曲后刷新界面；有音乐同步时才启用播放按钮。
        connect(&worker, &Monitor::updated, this, [=](QJsonObject v, QJsonObject song, QString link) {
            status->setText(link + "   ﹀");
            tray.setToolTip("LabDesk · " + link);
            QStringList fields{"cpu", "mem", "gpu", "temp"};
            for (int i = 0; i < 4; i++) {
                auto value = v.value(fields[i]);
                int n = qRound(value.toDouble());
                bars[i]->setValue(qBound(0, n, 100));
                numbers[i]->setText(value.isDouble() ? QString::number(n) + (i == 3 ? " °C" : " %") : "—");
            }
            speed->setText(QString("↓  下载  %1 MB/s       ↑  上传  %2 MB/s")
                               .arg(v["down"].toDouble(), 0, 'f', 2)
                               .arg(v["up"].toDouble(), 0, 'f', 2));
            playing = song["playing"].toBool();
            bool active = worker.share && !song.value("title").toString().isEmpty();
            for (auto b : {back, toggle, next})
                b->setEnabled(active);
            setControl(toggle, playing ? "暂停" : "播放");
            auto fit = [](QLabel *l, QString str) {
                l->setText(l->fontMetrics().elidedText(str, Qt::ElideRight, l->width()));
            };
            fit(title, active ? song.value("title").toString() : worker.share ? "等待 QQ 音乐" : "音乐同步已关闭");
            fit(artist,
                active ? song["artist"].toString() + "   " + song["album"].toString() : "请在开发板设置中开启音乐同步");
            state->setText(!active?"QQ 音乐":playing?"正在播放":"已暂停");
            if(cover->setArt(active ? song["cover"].toString() : QString())){
                auto tint=cover->tint();
                albumCard->setStyleSheet(QString("QFrame#music{background:qlineargradient(x1:0,y1:0,x2:1,y2:0.45,stop:0 #172f55,stop:1 %1);border:1px solid #bfcfed;border-radius:23px}").arg(tint.name()));
            }
        });
    }
};

int main(int argc, char **argv) {
    QApplication app(argc, argv);
    app.setWindowIcon(QIcon(":/labdesk.ico"));
    if(app.arguments().contains("--link-check")){
        // One fresh Bluetooth connection per invocation. No local queue or UI.
        Monitor m;
        QFile log("link-check.log");
        if(!log.open(QIODevice::Append))return 40;
        QElapsedTimer elapsed;elapsed.start();
        QObject::connect(&m,&Monitor::dailyReply,&app,[&](QJsonObject reply,bool){
            if(!reply.contains("data"))return;
            int version=reply.value("syncVersion").toInt();
            log.write(QString("%1 snapshot v%2 %3 ms\n").arg(app.arguments().size()>2?"cable":"bluetooth").arg(version).arg(elapsed.elapsed()).toUtf8());
            app.exit(version==2?0:41);
        });
        QTimer::singleShot(20000,&app,[&]{app.exit(42);});
        m.start();
        int rc=app.exec();
        m.requestInterruption();m.wait();
        return rc;
    }
    if(app.arguments().contains("--daily-check")){
        QTemporaryDir isolated;
        if(!isolated.isValid())return 31;
        app.setProperty("isolatedData",isolated.path());
        Window w;
        auto tabs=w.findChild<QTabWidget*>();
        bool captured=false;
        QObject::connect(&w.worker,&Monitor::dailyReply,&w,[&](QJsonObject r,bool){
            if(captured||!r.contains("data"))return;
            captured=true;
            tabs->setCurrentIndex(1);
            QTimer::singleShot(150,&w,[&]{
                w.grab().save("calendar.png");
                tabs->setCurrentIndex(2);
                QTimer::singleShot(150,&w,[&]{
                    w.grab().save("focus.png");
                    tabs->setCurrentIndex(1);
                    QTimer::singleShot(150,&w,[]{
                        if(auto dialog=qobject_cast<QDialog*>(QApplication::activeModalWidget())){
                            dialog->grab().save("schedule.png");
                            dialog->reject();
                        }
                    });
                    for(auto button:tabs->widget(1)->findChildren<QPushButton*>())
                        if(button->text().contains("新建")){button->click();break;}
                    if(auto settings=w.findChild<QPushButton*>("settings"))
                        settings->click();
                    QTimer::singleShot(250,&w,[&]{
                        if(auto dialog=w.findChild<QTabWidget*>())
                            w.grab().save("settings.png");
                        app.exit(0);
                    });
                });
            });
        });
        w.show();
        QTimer::singleShot(35000,&app,[&]{app.exit(7);});
        w.worker.start();
        auto result=app.exec();
        w.worker.requestInterruption();w.worker.wait();
        return result;
    }

    // --self-test 用于构建后自动检查：启动项切换、媒体接口、设置弹窗和托盘行为。
    if (app.arguments().contains("--self-test")) {
        // 在临时目录验证“移入启动文件夹 / 移回备份”的来回切换。
        QTemporaryDir temp;
        if (!temp.isValid())
            return 5;
        app.setProperty("isolatedData",temp.path());
        {
            const auto path=temp.filePath("queue-test.json");
            Outbox out(path);
            for(int i=0;i<5;++i)
                if(!out.push({{"op","save"},{"title",QString::number(i)}}))return 32;
            Outbox recovered(path);
            if(!recovered.ok()||recovered.size()!=6||recovered.at(5)["op"]!="finish"||
               recovered.projected({})["events"].toArray().size()!=5||
               out.at(0)["token"]!=recovered.at(0)["token"])return 33;
            auto first=recovered.at(0);
            if(!recovered.replace(0)||Outbox(path).index(first["token"].toString())!=-1)return 34;
        }
        auto link = temp.filePath("startup.lnk"), backup = temp.filePath("saved/disabled");
        QFile example(link);
        if (!example.open(QIODevice::WriteOnly))
            return 5;
        example.write("test");
        example.close();
        if (!setLoginShortcut(link, false, backup) || loginFileExists(link) || !setLoginShortcut(link, true, backup) ||
            !loginFileExists(link))
            return 6;
        // 在独立 MTA 线程里读取一次媒体会话，确认 WinRT 接口可用。
        auto check = QThread::create([] {
            auto hr = RoInitialize(RO_INIT_MULTITHREADED);
            bool ok = false;
            auto song = media(true, {}, ok);
            QFile log("check.txt");
            log.open(QIODevice::WriteOnly);
            log.write(QString("WinRT=%1 title=%2 cover=%3 key=%4")
                          .arg(hr)
                          .arg(!song.isEmpty())
                          .arg(song["cover"].toString().size())
                          .arg(!config("monitor.key").isEmpty())
                          .toUtf8());
            if (SUCCEEDED(hr))
                RoUninitialize();
        });
        check->start();
        check->wait();
        delete check;
        // 创建真实窗口；带 --preview 时填入示例歌曲并截图。
        TimeWheel test(0,23,12,56);
        auto key=[&](TimeWheel &wheel,int code){
            QKeyEvent event(QEvent::KeyPress,code,Qt::NoModifier);
            QApplication::sendEvent(&wheel,&event);
        };
        key(test,Qt::Key_Right);
        test.shift(4);
        if(test.value()!=780)return 13;
        test.shift(-4);
        if(test.value()!=776)return 14;
        test.shift(-777);
        if(test.value()!=1439)return 15;
        TimeWheel duration(1,180,50,0);
        key(duration,Qt::Key_Right);
        key(duration,Qt::Key_Up);
        if(duration.value()!=2999)return 16;
        duration.shift(-5000);
        if(duration.value()!=60)return 17;
        duration.shift(20000);
        if(duration.value()!=10800)return 18;
        Window w;
        w.show();
        app.processEvents();
        if (app.arguments().contains("--preview")) {
            QImage sample(256, 256, QImage::Format_RGB32);
            QPainter brush(&sample);
            QLinearGradient gradient(0, 0, 256, 256);
            gradient.setColorAt(0, QColor("#f99d89"));
            gradient.setColorAt(1, QColor("#5a49ce"));
            brush.fillRect(sample.rect(), gradient);
            brush.setPen(Qt::NoPen);
            brush.setBrush(QColor("#fff2ce"));
            brush.drawEllipse(90, 54, 76, 76);
            brush.setBrush(QColor("#433785"));
            brush.drawEllipse(-20, 152, 320, 200);
            brush.end();
            QByteArray encoded;
            QBuffer out(&encoded);
            out.open(QIODevice::WriteOnly);
            sample.save(&out, "PNG");
            w.worker.updated({{"cpu", 12}, {"mem", 53}, {"gpu", 8}, {"temp", 49}, {"down", 1.5}, {"up", 0.13}},
                             {{"title", "暮色海岸"},
                              {"artist", "LabDesk"},
                              {"album", "播放界面预览"},
                              {"playing", true},
                              {"cover", QString::fromLatin1(encoded.toBase64())}},
                             "蓝牙 · COM10");
            app.processEvents();
        }
        w.grab().save("preview.png");
        if(app.arguments().contains("--preview")){
            auto box=w.findChild<QComboBox *>("sceneChoice");
            if(!box)return 45;
            box->showPopup();
            app.processEvents();
            box->view()->window()->grab().save("scene-menu.png");
            box->hidePopup();
        }
        auto testTabs=w.findChild<QTabWidget*>();
        testTabs->setCurrentIndex(2);
        app.processEvents();
        w.grab().save("focus-cache.png");
        testTabs->setCurrentIndex(0);

        // 分钟+秒、时+分双列滚轮：截图并验证初始选中值。
        {
            int first = 0, second = 0;
            QTimer::singleShot(250, &w, [] {
                if (auto dialog = qobject_cast<QDialog *>(QApplication::activeModalWidget())) {
                    dialog->grab().save("duration_wheel.png");
                    dialog->accept();
                }
            });
            if (!pickTwoWheels(&w, "专注", "分钟", "秒", 1, 180, 25, 0, 59, 30, first, second) ||
                first != 25 || second != 30)
                return 11;
        }
        {
            int hour = 0, minute = 0;
            QTimer::singleShot(250, &w, [] {
                if (auto dialog = qobject_cast<QDialog *>(QApplication::activeModalWidget())) {
                    dialog->grab().save("time_wheel.png");
                    dialog->accept();
                }
            });
            if (!pickTwoWheels(&w, "选择提醒时间", "时", "分", 0, 23, 20, 0, 59, 35, hour, minute) ||
                hour != 20 || minute != 35)
                return 12;
        }

        // 自动操作“设备设置”弹窗：选择局域网、填写城市并检查保存结果。
        auto dialog = w.findChild<QTabWidget *>()->widget(3);
        w.worker.preferences({{"city", ""}, {"mode", "auto"}}, false);
        w.findChild<QPushButton *>("settings")->click();
        app.processEvents();
        for (auto b : dialog->findChildren<QPushButton *>())
            if (b->text() == "Wi-Fi 局域网" || b->text() == "手动设置")
                b->click();
        dialog->findChild<QLineEdit *>("city")->setText("杭州");
        dialog->findChild<QPushButton *>("save")->click();
        w.worker.preferences({{"city",""},{"mode","auto"}},false);
        if (w.worker.requested != QJsonObject{{"city", "杭州"}})
            return 3;
        w.worker.preferences({{"city","杭州"},{"mode","auto"}},true);
        w.worker.preferences({{"city","杭州"},{"mode","auto"}},false);
        if(w.worker.requested!=QJsonObject{{"mode","lan"}})return 35;
        w.worker.preferences({{"city","杭州"},{"mode","lan"}},true);
        app.processEvents();
        if (!dialog->findChild<QPushButton *>("save")->isEnabled())
            return 4;
        w.grab().save("settings.png");
        w.findChild<QTabWidget *>()->setCurrentIndex(0);

        // 验证最小化后是否隐藏到托盘，再恢复窗口。
        QEventLoop loop;
        QTimer::singleShot(100, &w, &QWidget::showMinimized);
        QTimer::singleShot(450, &loop, &QEventLoop::quit);
        loop.exec();
        bool hidden = !w.isVisible();
        w.restore();
        app.processEvents();
        QFile log("check.txt");
        log.open(QIODevice::Append);
        log.write(
            QString(" tray=%1 hidden=%2 restored=%3").arg(w.tray.isVisible()).arg(hidden).arg(w.isVisible()).toUtf8());
        return hidden && w.isVisible() ? 0 : 2;
    }
    // 单实例：已有程序在运行时，新进程直接退出，由旧实例负责恢复窗口。
    QLocalSocket existing;
    existing.connectToServer("LabDeskDesktopV2");
    if (existing.waitForConnected(350))
        return 0;
    QLocalServer server;
    server.setSocketOptions(QLocalServer::UserAccessOption);
    if (!server.listen("LabDeskDesktopV2"))
        return 1;
    app.setQuitOnLastWindowClosed(false);
    Window window;
    // 第二次运行程序时，通过本地套接字通知本实例弹出主窗口。
    QObject::connect(&server, &QLocalServer::newConnection, &window, [&] {
        server.nextPendingConnection()->deleteLater();
        window.restore();
    });
    // 登录自启使用 --tray：有托盘时隐藏主窗口，只驻留后台。
    if (!app.arguments().contains("--tray") || !window.tray.isVisible())
        window.show();
    window.worker.start();
    int code = app.exec();
    window.worker.requestInterruption();
    window.worker.wait();
    return code;
}
