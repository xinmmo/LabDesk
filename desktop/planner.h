#pragma once
#include "monitor.h"
#include "glass.h"
#include <QtWidgets>
#include <QPainter>
#include <QSet>
#include <cmath>
#include <climits>
#include <functional>
#include <utility>
#include <shellapi.h>

// 日历格子：隐藏默认导航栏/表头，自己画日期、今天、选中态和事件圆点。
class DayCalendar final : public QCalendarWidget {
    QSet<QDate> markedDays;

public:
    explicit DayCalendar(QWidget *parent = nullptr) : QCalendarWidget(parent) {
        setNavigationBarVisible(false);
        setVerticalHeaderFormat(QCalendarWidget::NoVerticalHeader);
        setHorizontalHeaderFormat(QCalendarWidget::NoHorizontalHeader);
        setGridVisible(false);
        setDateRange(QDate(2000, 1, 1), QDate(2100, 12, 31));
        setLocale(QLocale(QLocale::Chinese, QLocale::China));
        setFirstDayOfWeek(Qt::Monday);
        setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Expanding);
        setMinimumHeight(260);
        setStyleSheet(
            "QCalendarWidget{background:transparent;border:none;}"
            "QCalendarWidget QAbstractItemView{background:transparent;border:none;outline:0;"
            "selection-background-color:transparent;selection-color:transparent;}");
    }

    void setMarked(const QSet<QDate> &days) {
        markedDays = days;
        update();
    }

protected:
    void paintCell(QPainter *painter, const QRect &rect, QDate date) const override {
        painter->save();
        painter->setRenderHint(QPainter::Antialiasing);
        const bool selected = date == selectedDate();
        const bool today = date == QDate::currentDate();
        const bool current = date.month() == monthShown() && date.year() == yearShown();
        const bool weekend = date.dayOfWeek() >= 6;
        const bool marked = markedDays.contains(date);
        const QRectF cell = QRectF(rect).adjusted(5, 4, -5, -6);

        if (selected) {
            painter->setPen(Qt::NoPen);
            painter->setBrush(QColor("#1677e8"));
            painter->drawRoundedRect(cell, 12, 12);
        } else if (today) {
            painter->setPen(QPen(QColor("#8db9fb"), 1.5));
            painter->setBrush(QColor("#eaf4ff"));
            painter->drawRoundedRect(cell, 12, 12);
        }

        QColor color;
        if (selected)
            color = QColor("#ffffff");
        else if (!current)
            color = QColor("#c3cedd");
        else if (today)
            color = QColor("#0f6ed8");
        else if (weekend)
            color = QColor("#d06a4a");
        else
            color = QColor("#2a3b52");

        QFont dateFont = font();
        dateFont.setPixelSize(15);
        dateFont.setBold(selected || today);
        painter->setFont(dateFont);
        painter->setPen(color);
        const QRect textRect = rect.adjusted(0, 0, 0, marked ? -9 : 0);
        painter->drawText(textRect, Qt::AlignCenter, QString::number(date.day()));

        if (marked) {
            painter->setPen(Qt::NoPen);
            painter->setBrush(selected ? QColor("#ffffff") : today ? QColor("#1677e8") : QColor("#8db9fb"));
            painter->drawEllipse(QPointF(rect.center().x(), rect.bottom() - 7), 2.4, 2.4);
        }
        painter->restore();
    }
};

#include "timewheel.h"
#include "glass.h"
#include "controls.h"

#include "reminder_popup.h"
class Planner : public QWidget {
    FocusDial *dial=new FocusDial;
    QLabel *detail=new QLabel;
    Monitor &worker;
    QTabWidget *tabs;
    DayCalendar *calendar = new DayCalendar;
    QLabel *monthTitle = new QLabel;
    QListWidget *items=new QListWidget;
    QLabel *summary=new QLabel,*sync=new QLabel,*clock=new QLabel;
    QPushButton *message=new QPushButton;
    QComboBox *profiles=new GlassCombo;
    QLineEdit *name=new QLineEdit;
    QMap<QString,QSpinBox*> values;
    QMap<QString,QPushButton*> durationButtons;
    QMap<QString,QPair<int,int>> durations;
    QMap<QString,int> durationMax;
    QMap<QString,QCheckBox*> switches;
    QPushButton *toggle=nullptr,*stop=nullptr;
    QWidget *banner=nullptr;
    QJsonObject data,notice;
    QLabel *emptyNote=new QLabel("当天暂无安排，可点右上角新建");
    bool online=false,dirty=false;
    int revision=-1;
    QString shown,cache;
    ReminderPopup *popup=nullptr;
    Outbox queue{Monitor::storeDir()+"outbox.json"};
    QJsonObject confirmed;
    QString flying;
    bool resolving=false,ioError=false;
    QSet<QString> deferred;
    int protocol=0;
    QJsonObject baseline(QJsonObject cmd,const QJsonObject &snap)const{
        if(cmd["op"]=="profile")return snap["profiles"].toObject()[cmd["name"].toString()].toObject();
        if(cmd["op"]=="voice")return snap["voice"].toObject();
        return Outbox::find(snap,cmd["id"].toString());
    }
    bool saveLocal(QJsonObject cmd){
        if(!cmd.contains("base"))cmd["base"]=baseline(cmd,data);
        cmd.remove("rev");
        if(!queue.push(cmd)){
            QMessageBox::warning(this,"保存失败","无法写入本机队列，请检查存储空间和文件权限。");return false;
        }
        ioError=false;
        worker.queueIdle=false;
        data=queue.projected(confirmed);
        display();
        sync->setText("已保存到本机，待同步");
        pump();
        return true;
    }
    void resolve(QString token){
        int i=queue.index(token);
        if(i<0||resolving)return;
        auto cmd=queue.at(i);
        auto current=baseline(cmd,confirmed);
        resolving=true;
        QMessageBox box(QMessageBox::Warning,"同步冲突","这条记录需要核对。请展开详细信息查看两端内容。",QMessageBox::NoButton,this);
        auto mine=box.addButton("保留电脑修改",QMessageBox::AcceptRole);
        auto theirs=box.addButton("采用板端内容",QMessageBox::DestructiveRole);
        box.addButton("稍后处理",QMessageBox::RejectRole);
        box.setDetailedText("电脑修改\n"+QString::fromUtf8(QJsonDocument(cmd).toJson())+
                            "\n板端记录\n"+QString::fromUtf8(QJsonDocument(current).toJson()));
        box.exec();
        i=queue.index(token);
        if(i>=0&&box.clickedButton()==mine){
            cmd["base"]=current;cmd.remove("blocked");cmd["token"]=Outbox::key();
            if(cmd["op"]=="save")cmd["create"]=current.isEmpty();
            if(cmd["op"]=="done"&&current.isEmpty()){
                QMessageBox::information(this,"同步","板端已删除该记录，请选择采用板端内容或重新新建。");
            }else ioError=!queue.replace(i,cmd);
        }else if(i>=0&&box.clickedButton()==theirs)ioError=!queue.replace(i);
        else deferred.insert(token);
        data=queue.projected(confirmed);display();resolving=false;
    }
    void pump(){
        if(!online||protocol<2||resolving||!flying.isEmpty()||ioError||!queue.ok())return;
        QSet<QString> blocked;
        for(int i=0;i<queue.size();++i){
            auto cmd=queue.at(i);
            QString token=cmd["token"].toString(),group=cmd["id"].toString(cmd["op"].toString());
            if(cmd["blocked"].toBool()){
                blocked.insert(group);
                if(!deferred.contains(token)&&this->window()->isVisible()){
                    resolve(token);return;
                }
                continue;
            }
            if(blocked.contains(group))continue;
            if(cmd["op"]=="finish"&&!cmd["started"].toBool()){
                cmd["started"]=true;
                if(!queue.replace(i,cmd)){ioError=true;return;}
            }
            cmd.remove("started");
            if(worker.submit(cmd))flying=token;
            break;
        }
    }
    static QLabel *heading(QString s) {
        auto l=new QLabel(s);
        l->setFixedHeight(32);
        l->setStyleSheet("font-size:18px;font-weight:650;");
        return l;
    }
    static QPushButton *button(QString s,QBoxLayout *row,std::function<void()> fn,bool main=false){
        auto b=new QPushButton(s);b->setObjectName(main?"library":"appearance");
        b->setMinimumHeight(38);row->addWidget(b);
        connect(b,&QPushButton::clicked,b,[fn]{fn();});return b;
    }
    bool submit(QJsonObject op) {
        auto kind=op["op"].toString();
        if(kind=="save"||kind=="profile"||kind=="done"||kind=="delete"){
            if(kind=="done")op["target"]=!baseline(op,data)["done"].toBool();
            bool ok=saveLocal(op);
            if(ok&&kind=="profile")dirty=false;
            return ok;
        }
        if(!online||revision!=data["rev"].toInt()){
            QMessageBox::information(this,"日常助手","当前只读，请等待终端同步后再试。");
            return false;
        }
        op["rev"]=revision;
        if(!worker.submit(op)){
            QMessageBox::information(this,"日常助手","正在同步，请稍后重试。");
            return false;
        }
        sync->setText("等待终端确认…");
        return true;
    }
    void display() {
        QSet<QDate> marked;
        for (auto it : data["events"].toArray()) {
            auto e = it.toObject();
            if (e["done"].toBool())
                continue;
            auto date = QDate::fromString(e["date"].toString(), Qt::ISODate);
            if (date.isValid())
                marked.insert(date);
        }
        calendar->setMarked(marked);
        auto day=calendar->selectedDate();
        auto date=day.toString(Qt::ISODate);
        auto stat=data["stats"].toObject()[date].toArray();
        auto lunar=day.toString("yyyy-MM")==data["month"].toString()?data["lunar"].toArray().at(day.day()-1).toString():QString();
        summary->setText(day.toString("MM 月 dd 日  ") + lunar + QString("\n已完成 %1 轮   ·   %2 分钟").arg(stat.at(0).toInt()).arg(stat.at(1).toInt()));
        QString selected=items->currentItem()?items->currentItem()->data(Qt::UserRole).toJsonObject()["id"].toString():"";
        items->clear();
        for(auto it:data["events"].toArray()){
            auto e=it.toObject();
            auto kind=e["kind"].toString(),when=e["date"].toString();
            if(when!=date && !(kind=="倒计日" && when>date&&!e["done"].toBool()))continue;
            auto prefix=kind=="倒计日"?QString("剩 %1 天").arg(day.daysTo(QDate::fromString(when,Qt::ISODate))):kind=="待办"?kind:e["time"].toString();
            auto item=new QListWidgetItem((e["done"].toBool()?"✓  ":"○  ")+prefix+"    "+e["title"].toString(),items);
            item->setForeground(QColor(e["done"].toBool()?"#168958":kind=="倒计日"?"#a65d12":kind=="待办"?"#6449b3":"#1463a7"));
            item->setData(Qt::UserRole,e);item->setToolTip(e["title"].toString());
            if(selected==e["id"].toString())items->setCurrentItem(item);
        }
        emptyNote->setVisible(items->count()==0);
    }
    void edit(bool add){
        if(!add&&!items->currentItem())return;
        QJsonObject e=add?QJsonObject{}:items->currentItem()->data(Qt::UserRole).toJsonObject();
        QDialog d(this);d.setWindowTitle(add?"新建安排":"编辑安排");d.setMinimumWidth(480);
        auto l=new QFormLayout(&d);l->setSpacing(16);
        GlassCombo kind;kind.addItems({"日程","待办","倒计日"});kind.setCurrentText(e["kind"].toString());
        QLineEdit title(e["title"].toString());title.setMaxLength(64);
        QDateEdit date(add?calendar->selectedDate():QDate::fromString(e["date"].toString(),Qt::ISODate));date.setCalendarPopup(true);
        QTime time(add?QTime::currentTime().addSecs(1800):QTime::fromString(e["time"].toString(),"HH:mm"));
        auto timeButton=new QPushButton(time.toString("HH:mm"));
        timeButton->setStyleSheet("QPushButton{border:1px solid #dde3ee;border-radius:8px;background:white;padding:8px;font-weight:400;font-size:14px;color:#1d1d1f} QPushButton:hover{background:#f3f7ff;border-color:#9cc4ff}");
        connect(timeButton,&QPushButton::clicked,this,[&,timeButton]{
            int hour=time.hour(),minute=time.minute();
            if(pickTwoWheels(&d,"选择提醒时间","时","分",0,23,hour,0,59,minute,hour,minute)){
                time=QTime(hour,minute);
                timeButton->setText(time.toString("HH:mm"));
            }
        });
        l->addRow("类型",&kind);l->addRow("内容",&title);l->addRow("日期",&date);l->addRow("时间",timeButton);
        auto buttons=new QHBoxLayout;l->addRow(buttons);
        button("取消",buttons,[&]{d.reject();});button("保存",buttons,[&]{if(!title.text().trimmed().isEmpty())d.accept();},true);
        if(d.exec()){
            submit({{"op","save"},{"base",e},{"kind",kind.currentText()},{"title",title.text().trimmed()},{"date",date.date().toString(Qt::ISODate)},{"time",time.toString("HH:mm")},{"id",e.value("id").toString()}});
        }
    }
    void editDuration(const QString &id, const QString &label) {
        auto pair=durations.value(id,qMakePair(0,0));
        int minutes=pair.first,seconds=pair.second;
        if(pickTwoWheels(this,label,"分钟","秒",1,durationMax.value(id,180),minutes,
                         0,59,seconds,minutes,seconds)){
            durations[id]=qMakePair(minutes,seconds);
            durationButtons[id]->setText(QString("%1 分 %2 秒").arg(minutes).arg(seconds,2,10,QChar('0')));
            dirty=true;
        }
    }
    void loadProfile(QString id){
        auto cfg=data["profiles"].toObject()[id].toObject();
        if(cfg.isEmpty())return;
        name->setText(id);
        for(auto k:values.keys())values[k]->setValue(cfg[k].toInt());
        for(auto k:durationButtons.keys()){
            int m=cfg[k].toInt(),s=cfg[k+"Sec"].toInt();
            durations[k]=qMakePair(m,s);
            durationButtons[k]->setText(QString("%1 分 %2 秒").arg(m).arg(s,2,10,QChar('0')));
        }
        for(auto k:switches.keys())switches[k]->setChecked(cfg[k].toBool());
        dirty=false;
    }
    void notify(QJsonObject n){
        notice=n;
        QString id=n["id"].toString();
        if(id==shown)return;
        shown=id;
        popup->present(id,n["text"].toString());
        banner->setVisible(!id.isEmpty());
        if(id.isEmpty())return;
        auto text=n["text"].toString();
        message->setToolTip(text);
        message->setText(message->fontMetrics().elidedText(text,Qt::ElideRight,145));
    }
public:
    QLabel *compact=new QLabel("等待同步…");
    QLabel *syncStatus() const{return sync;}
    Planner(Monitor &m,QTabWidget *t,QWidget *parent,QHBoxLayout *header):worker(m),tabs(t){
        popup=new ReminderPopup(parent);
        popup->action=[this](QString op){submit({{"op",op},{"id",notice["id"]}});};
        worker.enqueue=[this](QJsonObject cmd){return saveLocal(cmd);};
        cache=Monitor::storeDir()+"daily.json";
        QDir().mkpath(QFileInfo(cache).absolutePath());
        QFile f(cache);if(f.open(QIODevice::ReadOnly))confirmed=QJsonDocument::fromJson(f.readAll()).object();
        data=queue.projected(confirmed);
        sync->setContextMenuPolicy(Qt::CustomContextMenu);
        connect(sync,&QLabel::customContextMenuRequested,this,[this]{deferred.clear();ioError=false;pump();});
        banner=new QFrame(parent);banner->setObjectName("panel");
        auto bar=new QHBoxLayout(banner);bar->setContentsMargins(12,3,3,3);bar->setSpacing(6);
        message->setStyleSheet("background:transparent;color:#173357;font-size:13px");
        message->setCursor(Qt::PointingHandCursor);
        connect(message,&QPushButton::clicked,this,[this]{
            QMessageBox box(QMessageBox::Information,"日常提醒",QString(),QMessageBox::Ok,this);
            box.setTextFormat(Qt::PlainText);box.setText(message->toolTip());box.exec();
        });
        bar->addWidget(message,1);
        button("稍后提醒",bar,[this]{submit({{"op","later"},{"id",notice["id"]}});});
        button("知道了",bar,[this]{submit({{"op","ack"},{"id",notice["id"]}});},true);
        header->insertWidget(header->count()-1,banner);banner->hide();
        tabs->addTab(this,"日历与待办");
        auto layout=new QVBoxLayout(this);auto columns=new QHBoxLayout;layout->addLayout(columns,1);
        auto left=new QVBoxLayout;columns->addLayout(left,1);auto right=glassCard(columns,1);
        // 日历卡片：月标题、星期行、日期网格和当日统计放在同一张圆角卡片里。
        auto calendarCard=new QFrame;calendarCard->setObjectName("calendarCard");
        calendarCard->setStyleSheet("QFrame#calendarCard{background:rgba(255,255,255,180);border:1px solid white;border-radius:18px;}");
        auto cardLayout=new QVBoxLayout(calendarCard);
        cardLayout->setContentsMargins(16,14,16,16);cardLayout->setSpacing(8);
        auto monthRow=new QHBoxLayout;monthRow->setSpacing(6);cardLayout->addLayout(monthRow);
        monthTitle->setStyleSheet("color:#1e2e44;font-size:19px;font-weight:700;background:transparent;border:none;");
        monthTitle->setText(calendar->locale().monthName(calendar->monthShown(),QLocale::LongFormat)+" "+QString::number(calendar->yearShown()));
        monthRow->addWidget(monthTitle);monthRow->addStretch();
        auto navButton=[](QString text,int width,int size){
            auto b=new QPushButton(text);b->setFixedSize(width,32);b->setCursor(Qt::PointingHandCursor);
            b->setStyleSheet(QString("QPushButton{background:#eaf3ff;color:#1677e8;border:none;border-radius:11px;font-size:%1px;font-weight:700;} QPushButton:hover{background:#dcebff;} QPushButton:pressed{background:#cfe3ff;}").arg(size));
            return b;
        };
        auto todayButton=navButton("今天",44,12),prevButton=navButton("‹",32,18),nextButton=navButton("›",32,18);
        monthRow->addWidget(todayButton);monthRow->addWidget(prevButton);monthRow->addWidget(nextButton);
        auto weekRow=new QHBoxLayout;weekRow->setSpacing(0);cardLayout->addLayout(weekRow);
        QStringList weekNames{"一","二","三","四","五","六","日"};
        for(int i=0;i<weekNames.size();i++){
            auto l=new QLabel(weekNames[i]);l->setAlignment(Qt::AlignCenter);
            l->setStyleSheet(QString("color:%1;font-size:12px;font-weight:600;background:transparent;border:none;").arg(i>=5?"#d06a4a":"#8292a8"));
            weekRow->addWidget(l,1);
        }
        cardLayout->addWidget(calendar,1);
        cardLayout->addWidget(summary);
        summary->setWordWrap(true);summary->setMinimumHeight(74);
        left->addWidget(calendarCard,1);
        auto title=new QHBoxLayout;right->addLayout(title);title->addWidget(heading("当日安排"));title->addStretch();
        button("＋ 新建",title,[this]{edit(true);},true);
        items->setStyleSheet("QListWidget{border:0;background:white;border-radius:14px} QListWidget::item{padding:14px} QListWidget::item:selected{background:#dcecff;color:#0060ca}");
        auto hintLayout=new QVBoxLayout(items->viewport());
        emptyNote->setAlignment(Qt::AlignCenter);
        emptyNote->setStyleSheet("color:#75869b;background:transparent;font-size:14px");
        emptyNote->setAttribute(Qt::WA_TransparentForMouseEvents);
        hintLayout->addWidget(emptyNote);
        right->addWidget(items);auto actions=new QHBoxLayout;right->addLayout(actions);
        button("编辑",actions,[this]{edit(false);});
        button("切换完成",actions,[this]{if(auto i=items->currentItem())submit({{"op","done"},{"id",i->data(Qt::UserRole).toJsonObject()["id"]}});});
        button("删除",actions,[this]{if(auto i=items->currentItem()){
            auto id=i->data(Qt::UserRole).toJsonObject()["id"].toString();
            if(QMessageBox::question(this,"删除安排","确认删除选中的安排？")==QMessageBox::Yes)submit({{"op","delete"},{"id",id}});
        }});
        layout->setContentsMargins(8, 10, 8, 8);
        columns->setSpacing(14);
        left->setSpacing(10);
        right->setSpacing(10);
        summary->setStyleSheet("QLabel { background:#f1f6fd; color:#244566; border:1px solid #dbe8f7; border-radius:12px; padding:10px 14px; font-size:13px; }");
        items->setStyleSheet(items->styleSheet() + " QListWidget { border:1px solid #dbe6f3; border-radius:14px; background:transparent; } QListWidget::item { border-bottom:1px solid #edf2f7; padding:12px 14px; color:#243b53; } QListWidget::item:selected { background:#e6f1ff; color:#1257a6; }");
        emptyNote->setStyleSheet("color:#71859b; background:transparent; font-size:14px;");
        connect(prevButton,&QPushButton::clicked,calendar,&QCalendarWidget::showPreviousMonth);
        connect(nextButton,&QPushButton::clicked,calendar,&QCalendarWidget::showNextMonth);
        connect(todayButton,&QPushButton::clicked,calendar,&QCalendarWidget::showToday);
        connect(calendar,&QCalendarWidget::selectionChanged,this,&Planner::display);
        connect(calendar,&QCalendarWidget::currentPageChanged,this,[this](int y,int m){
            monthTitle->setText(calendar->locale().monthName(m,QLocale::LongFormat)+" "+QString::number(y));
            QMutexLocker g(&worker.mutex);
            worker.month=QDate(y,m,1).toString("yyyy-MM");
        });
        connect(items,&QListWidget::itemDoubleClicked,this,[this]{edit(false);});
        auto prefs=new QWidget;tabs->addTab(prefs,"专注与提醒");
        auto box=new QVBoxLayout(prefs);
        box->setContentsMargins(0,0,0,8);box->setSpacing(13);
        auto hero=glassCard(box,0,"hero");
        auto h=new QHBoxLayout;hero->addLayout(h);h->setSpacing(22);h->addWidget(dial);
        auto info=new QVBoxLayout;h->addLayout(info,1);
        auto titleLine=new QHBoxLayout;info->addLayout(titleLine);
        clock->setStyleSheet("font-weight:700;font-size:23px;color:#11233f");
        titleLine->addWidget(clock);titleLine->addStretch();
        profiles->setMinimumWidth(135);profiles->setToolTip("选择要编辑的方案，保存后启用");
        titleLine->addWidget(profiles);
        detail->setStyleSheet("color:#405679;font-size:14px");
        info->addWidget(detail);
        auto row=new QHBoxLayout;info->addLayout(row);
        toggle=button("开始",row,[this]{auto t=data["timer"].toObject();submit({{"op",t.isEmpty()?"start":t.contains("left")?"resume":"pause"}});},true);
        stop=button("结束",row,[this]{submit({{"op","stop"}});});
        row->addStretch();
        auto cards=new QHBoxLayout;box->addLayout(cards,1);cards->setSpacing(16);
        auto plan=glassCard(cards,1),life=glassCard(cards,1);
        plan->addWidget(heading("专注方案"));life->addWidget(heading("生活提醒"));
        auto r=new QHBoxLayout;box->addLayout(r);r->addStretch();
        r->addWidget(new QLabel("方案名称"));
        r->addWidget(name);name->setMaxLength(16);name->setPlaceholderText("输入新名称另存");
        button("保存并启用",r,[this]{
            QJsonObject cfg;
            for(auto k:values.keys())cfg[k]=values[k]->value();
            for(auto k:durationButtons.keys()){
                cfg[k]=durations[k].first;
                cfg[k+"Sec"]=durations[k].second;
            }
            for(auto k:switches.keys())cfg[k]=switches[k]->isChecked();
            submit({{"op","profile"},{"name",name->text().trimmed()},{"cfg",cfg}});
        },true);
        connect(profiles,&QComboBox::textActivated,this,[this](const QString &id){
            loadProfile(id);
            dirty=id!=data.value("name").toString();
        });
        connect(name,&QLineEdit::textEdited,this,[this]{dirty=true;});
        QStringList labels={"专注时长","短休息","长休息","长休息周期 / 轮","喝水","起身活动","稍后提醒","提示音量 %","勿扰开始","结束"};
        QStringList ids={"focus","short","long","cycles","water","move","snooze","volume","quietStart","quietEnd"};
        QStringList timed={"focus","short","long","water","move","snooze"};
        QList<int> max={180,90,120,20,360,360,120,100,23,23};
        for(int i=0;i<10;i++){
            auto fieldRow=new QHBoxLayout;
            auto fieldLine=new QWidget;
            fieldRow->setContentsMargins(0,0,0,0);
            fieldLine->setLayout(fieldRow);
            fieldLine->setMinimumHeight(35);
            (i<4?plan:life)->addWidget(fieldLine,1);
            if(i==8){ // 勿扰时段的起止时间放在同一行
                auto sw=new MusicSwitch;sw->setText("夜间免打扰");
                switches["quiet"]=sw;fieldRow->addWidget(sw,1);
                connect(sw,&QCheckBox::clicked,this,[this]{dirty=true;});
                for(auto id:{"quietStart","quietEnd"}){
                    auto v=values[id]=new QSpinBox;
                    v->setRange(0,23);v->setSuffix(" 时");v->setButtonSymbols(QAbstractSpinBox::NoButtons);
                    v->setAlignment(Qt::AlignCenter);v->setFixedWidth(60);
                    v->setAccessibleName(QString(id)=="quietStart"?"勿扰开始小时":"勿扰结束小时");
                    if(QString(id)=="quietEnd")fieldRow->addWidget(new QLabel("–"));
                    fieldRow->addWidget(v);
                    connect(v,&QSpinBox::valueChanged,this,[this]{dirty=true;});
                }
                break;
            }
            if(i>=4){
                auto badge=new QLabel;
                auto color=QStringList{"#168bfe","#15a97a","#ef9524","#6480a3"}[i-4];
                badge->setPixmap(i<6?reminderSymbol(i==4).scaled(18,18,Qt::KeepAspectRatio,Qt::SmoothTransformation):glyph(i==6?0xe916:0xe767,Qt::white).pixmap(18,18));
                badge->setAlignment(Qt::AlignCenter);badge->setFixedSize(28,28);
                badge->setStyleSheet("background:"+color+";border-radius:9px");
                fieldRow->addWidget(badge);
            }
            fieldRow->addWidget(new QLabel(labels[i]));fieldRow->addStretch();
            if(i==4||i==5){
                auto sw=new MusicSwitch;sw->setText("");sw->setFixedWidth(48);sw->setAccessibleName(labels[i]);
                switches[i==4?"waterOn":"moveOn"]=sw;
                fieldRow->addWidget(sw);
                connect(sw,&QCheckBox::clicked,this,[this]{dirty=true;});
            }
            if(timed.contains(ids[i])){
                auto editor=durationButtons[ids[i]]=new QPushButton("—");
                durationMax[ids[i]]=max[i];
                editor->setStyleSheet("QPushButton{border:1px solid white;border-radius:11px;background:rgba(255,255,255,176);padding:6px;font-weight:600;font-size:14px;color:#0865d5} QPushButton:hover{background:#f3f7ff;border-color:#9cc4ff}");
                QString title=labels[i];
                connect(editor,&QPushButton::clicked,this,[this,id=ids[i],title]{editDuration(id,title);});
                editor->setMinimumWidth(111);fieldRow->insertWidget(fieldRow->count()-int(i==4||i==5),editor);
                continue;
            }
            auto v=values[ids[i]]=new QSpinBox;v->setRange(ids[i]=="cycles"?1:0,max[i]);
            v->setButtonSymbols(QAbstractSpinBox::NoButtons);
            v->setAlignment(Qt::AlignCenter);
            auto holder=new QWidget;
            auto field=new QHBoxLayout(holder);
            field->setContentsMargins(0,0,0,0);
            field->setSpacing(3);
            auto step=[field,v](int delta){
                auto b=new QPushButton(delta<0?"−":"+");
                b->setAccessibleName(delta<0?"减少":"增加");
                b->setAutoRepeat(true);
                b->setFixedSize(32,32);
                b->setStyleSheet("QPushButton{padding:0;border:none;border-radius:9px;background:#e2edff;color:#006ada;font-size:20px} QPushButton:hover{background:#d3e5ff} QPushButton:pressed{background:#066feb;color:white}");
                connect(b,&QPushButton::clicked,v,[v,delta]{delta<0?v->stepDown():v->stepUp();});
                field->addWidget(b);
            };
            step(-1);field->addWidget(v,1);step(1);
            holder->setFixedSize(138,36);fieldRow->addWidget(holder);
            connect(v,&QSpinBox::valueChanged,this,[this]{dirty=true;});
        }
        for(auto id:{"focusOn","read"}){
            auto sw=switches[id]=new MusicSwitch;
            sw->setText(QString(id)=="read"?"AI 本地朗读":"专注提醒");
            auto line=new QWidget;
            auto lineBox=new QHBoxLayout(line);
            lineBox->setContentsMargins(0,0,0,0);lineBox->addWidget(sw);
            plan->addWidget(line,1);
            connect(sw,&QCheckBox::clicked,this,[this]{dirty=true;});
        }
        prefs->setStyleSheet("QSpinBox,QComboBox,QLineEdit{border:1px solid #dde3ee;border-radius:8px;background:white;padding:5px;min-height:21px} QSpinBox:focus,QLineEdit:focus{border-color:#087aff} QComboBox::drop-down{border:none;width:24px} QComboBox{padding-right:24px} QComboBox:disabled{background:#eef2f7;color:#94a0b0;border-color:#e3e9f1}");
        sync->setText("正在连接终端…");sync->setStyleSheet("color:#657587;font-size:13px");
        sync->setWordWrap(true);
        sync->setStyleSheet("color:#405675;font-size:12px");
        connect(&worker,&Monitor::dailyReply,this,&Planner::refresh);
        refresh({},false);
    }
    void refresh(QJsonObject reply,bool sent){
        if(reply.contains("data")){
            confirmed=reply["data"].toObject();
            QSaveFile file(cache);
            if(file.open(QIODevice::WriteOnly)){file.write(QJsonDocument(confirmed).toJson());file.commit();}
        }
        protocol=reply["syncVersion"].toInt();
        bool queued=sent&&!flying.isEmpty();
        if(queued){
            int i=queue.index(flying);
            if(i>=0){
                auto cmd=queue.at(i);
                if(reply["token"]==flying&&reply.contains("applied")){
                    ioError=!queue.replace(i);
                    emit worker.queuedResult(cmd["op"].toString(),"板端已保存");
                }else if(reply["conflict"].toBool()||!reply["error"].toString().isEmpty()){
                    cmd["blocked"]=true;ioError=!queue.replace(i,cmd);
                }
            }
            flying.clear();
        }
        worker.queueIdle=queue.size()==0;
        if(reply.contains("data")||queued)data=queue.projected(confirmed);
        revision=reply.value("rev").toInt(-1);
        online=revision>=0 && data["rev"].toInt(-2)==revision;
        if(!reply.isEmpty())notify(reply.value("notice").toObject());else notify({});
        sync->setText(online?"已同步 · "+QTime::currentTime().toString("HH:mm:ss"):reply.isEmpty()?"离线 · 上次同步内容仅供查看":"正在分批同步…");
        if(queue.size())sync->setText(!deferred.isEmpty()?"存在冲突 · 右键处理":online&&protocol<2?"待同步 · 请升级板端":
                 QString("%1 · 待同步 %2 项").arg(online?"在线":"本地已保存").arg(queue.size()));
        if(ioError||!queue.ok())sync->setText("本地队列异常 · 请检查文件");
        if(sent&&!queued&&(!reply["error"].toString().isEmpty()||reply.isEmpty()))
            QMessageBox::information(this,"同步",reply.isEmpty()?"未收到确认，请重连核对。":reply["error"].toString());
        banner->setEnabled(online);
        toggle->setEnabled(online);
        tabs->widget(2)->setEnabled(!data["profiles"].toObject().isEmpty());
        pump();
        if(reply.contains("data") || (reply.isEmpty() && summary->text().isEmpty())){
            display();
            if(!dirty){
                profiles->clear();profiles->addItems(data["profiles"].toObject().keys());
                profiles->setCurrentText(data["name"].toString());loadProfile(profiles->currentText());
            }
        }
        const auto t=data.value("timer").toObject();
        int sec=t.contains("left")?t["left"].toInt():qMax(0,t["end"].toInt()-reply["now"].toInt());
        const auto cfg=data.value("cfg").toObject();
        const int full=cfg["focus"].toInt(50)*60+cfg["focusSec"].toInt();
        bool rest=!t.isEmpty()&&t["phase"]!="focus";
        int cycles=qMax(1,cfg["cycles"].toInt(3));
        int round=data.value("round").toInt();
        int next=cfg[round+1>=cycles?"long":"short"].toInt();
        int nextSec=cfg[round+1>=cycles?"longSec":"shortSec"].toInt();
        QString nextTime=QString("%1 分钟").arg(next)+(nextSec?QString(" %1 秒").arg(nextSec):QString());
        dial->display(!online?-1:t.isEmpty()?full:sec,t.isEmpty()?full:t["total"].toInt());
        clock->setText(!online?"等待连接":t.isEmpty()?"准备专注":t.contains("left")?"已暂停":rest?"休息中":"专注中");
        detail->setText(!online?"离线 · 保存后自动同步":rest?"休息结束后，确认开始下一轮":QString("第 %1 轮 / 共 %2 轮　·　接下来休息 %3").arg(round+1).arg(cycles).arg(nextTime));
        compact->setText(online?data["name"].toString()+"　 ·　"+clock->text()+"　"+dial->digits():"日常助手　·　等待终端同步");
        compact->setTextFormat(Qt::PlainText);
        toggle->setText(t.isEmpty()?"开始专注":t.contains("left")?"继续":"暂停");stop->setEnabled(online&&!t.isEmpty());
    }
};
