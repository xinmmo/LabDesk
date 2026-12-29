#pragma once
#include <QtWidgets>
#include <windows.h>

// A tool window never activates or takes keyboard focus.
class ReminderPopup final : public QFrame {
    QLabel *body=new QLabel;
    QTimer poll;
    int remaining=0;
    static bool fullscreen(){
        HWND h=GetForegroundWindow();
        if(!h||IsIconic(h)||h==GetDesktopWindow()||h==GetShellWindow())return false;
        wchar_t cls[128]={};GetClassNameW(h,cls,128);
        if(!wcscmp(cls,L"Progman")||!wcscmp(cls,L"WorkerW")||!wcscmp(cls,L"Shell_TrayWnd"))return false;
        RECT r;MONITORINFO mi{sizeof(mi)};
        if(!GetClientRect(h,&r)||!GetMonitorInfoW(MonitorFromWindow(h,MONITOR_DEFAULTTONEAREST),&mi))return false;
        MapWindowPoints(h,nullptr,reinterpret_cast<POINT*>(&r),2);
        auto m=mi.rcMonitor;
        return r.left<=m.left&&r.right>=m.right&&r.top<=m.top&&r.bottom>=m.bottom;
    }
public:
    explicit ReminderPopup(QWidget *owner):QFrame(owner,Qt::Tool|Qt::FramelessWindowHint|Qt::WindowStaysOnTopHint|Qt::WindowDoesNotAcceptFocus){
        setAttribute(Qt::WA_ShowWithoutActivating);
        setAttribute(Qt::WA_QuitOnClose,false);
        setObjectName("labNotice");
        setStyleSheet("#labNotice{background:#edf5ff;border:1px solid #a8c7ed;border-radius:14px;} "
                      "#labNotice QLabel{background:transparent;color:#162d50;font-size:15px;}"
                      "#labNotice QPushButton{background:#116bd8;color:white;border-radius:10px;padding:6px 12px;}");
        auto l=new QVBoxLayout(this);l->setContentsMargins(18,12,16,14);
        auto top=new QHBoxLayout;
        top->addWidget(new QLabel("<b>LabDesk</b>　日常提醒"));top->addStretch();
        auto close=new QPushButton("×");top->addWidget(close);l->addLayout(top);
        connect(close,&QPushButton::clicked,this,&QWidget::hide);
        body->setTextFormat(Qt::PlainText);body->setWordWrap(true);body->setMaximumHeight(88);
        l->addWidget(body);
        auto row=new QHBoxLayout;row->addStretch();l->addLayout(row);
        for(auto pair:{qMakePair(QString("稍后提醒"),QString("later")),qMakePair(QString("知道了"),QString("ack"))}){
            auto b=new QPushButton(pair.first);row->addWidget(b);
            connect(b,&QPushButton::clicked,this,[this,pair]{hide();if(action)action(pair.second);});
        }
        setFixedWidth(338);
        connect(&poll,&QTimer::timeout,this,[this]{
            if(!isVisible()){poll.stop();return;}
            if(fullscreen()||(!underMouse()&&(remaining-=200)<=0))hide();
        });
    }
    std::function<void(QString)> action;
    void present(QString id,QString text){
        hide();
        if(id.isEmpty())return;
        QSettings prefs("LabDesk","Desktop");
        auto seen=prefs.value("handledNotifications").toStringList();
        if(seen.contains(id))return;
        seen.prepend(id);prefs.setValue("handledNotifications",seen.mid(0,256));
        if(fullscreen())return;
        body->setText(text);body->setToolTip(text);adjustSize();
        auto box=QGuiApplication::primaryScreen()->availableGeometry();
        move(box.right()-width()-15,box.bottom()-height()-15);
        remaining=8000;show();poll.start(200);
    }
};
