#pragma once
#include <QtWidgets>
#include <cmath>

// 单个总值提供两列的读数。拖动偏移始终小于半格，确认无需等待动画完成。
class TimeWheel final : public QWidget {
    int total, minimum, maximum, column=0;
    bool cyclic, held=false, dragged=false;
    double fraction=0, speed=0, residual=0, startY=0, lastY=0;
    QElapsedTimer elapsed;
    QTimer motion;
    int bound(int n) const {return cyclic ? (n%1440+1440)%1440 : qBound(minimum,n,maximum);}
    void selectColumn(int col){
        if(column!=col) residual=0;
        column=col;
        motion.stop();
        fraction=speed=0;
        update();
    }
    void moveRows(double d){
        fraction+=d;
        int n=qRound(fraction);
        fraction-=n;
        if(n&&!shift(n))fraction=speed=0;
        update();
    }
    void drag(double y){
        if(!held||(!dragged && std::abs(y-startY)<4))return;
        dragged=true;
        double delta=(lastY-y)*5/height();
        speed=qBound(-.38,delta*16/qMax<qint64>(8,elapsed.restart()),.38);
        moveRows(delta);
        lastY=y;
    }
public:
    TimeWheel(int low,int high,int first,int second,QWidget *parent=nullptr)
        : QWidget(parent),minimum(low*60),maximum(high*60),cyclic(low==0 && high==23) {
        total=bound(first*60+second);
        setFocusPolicy(Qt::StrongFocus);
        setCursor(Qt::SizeVerCursor);
        setAccessibleName(cyclic?"小时和分钟":"分钟和秒");
        motion.setInterval(16);
        connect(&motion,&QTimer::timeout,this,[this]{
            if(std::abs(speed)>.012){moveRows(speed);speed*=.87;}
            else if(std::abs(fraction)>.01)fraction*=.60;
            else {motion.stop();fraction=0;}
            update();
        });
    }
    int value() const {return total;}
    bool shift(int steps){
        int raw=total+steps*(column?1:60);
        total=bound(raw);
        update();
        return cyclic||raw==total;
    }
protected:
    void wheelEvent(QWheelEvent *e) override {
        int pixel=e->pixelDelta().y(), angle=e->angleDelta().y();
        if(!pixel&&!angle){e->ignore();return;}
        selectColumn(e->position().x()>=width()/2);
        residual-=pixel?pixel*5./height():angle/120.;
        int n=int(residual);
        residual-=n;
        shift(n);
        e->accept();
    }
    void mousePressEvent(QMouseEvent *e) override {
        if(e->button()!=Qt::LeftButton)return;
        dragged=motion.isActive();
        selectColumn(e->position().x()>=width()/2);
        held=true; residual=0;
        startY=lastY=e->position().y();
        elapsed.start();
    }
    void mouseMoveEvent(QMouseEvent *e) override {drag(e->position().y());}
    void mouseReleaseEvent(QMouseEvent *e) override {
        if(!held)return;
        if(e->position().y()!=lastY)drag(e->position().y());
        held=false;
        if(!dragged)shift(int(e->position().y()*5/height())-2);
        else if(elapsed.elapsed()>55||std::abs(speed)<.15)speed=0;
        motion.start();
    }
    void keyPressEvent(QKeyEvent *e) override {
        switch(e->key()){
        case Qt::Key_Left:selectColumn(0);break;
        case Qt::Key_Right:selectColumn(1);break;
        case Qt::Key_Up:case Qt::Key_Down:selectColumn(column);shift(e->key()==Qt::Key_Up?-1:1);break;
        default:QWidget::keyPressEvent(e);
        }
    }
    void paintEvent(QPaintEvent*) override {
        QPainter p(this);
        p.setRenderHint(QPainter::Antialiasing);
        const double h=height()/5.,w=width()/2.;
        p.setPen(QPen(QColor(255,255,255,220)));
        p.setBrush(QColor(255,255,255,190));
        p.drawRoundedRect(QRectF(1,2*h,width()-2,h),14,14);
        for(int c=0;c<2;++c)for(int i=-3;i<=3;++i){
            int raw=total+i*(c?1:60);
            if(!cyclic&&raw!=bound(raw))continue;
            int n=c?bound(raw)%60:bound(raw)/60;
            double pos=i-(column==c?fraction:0);
            QFont f("Segoe UI");
            f.setPixelSize(i?23:32);f.setBold(!i);p.setFont(f);
            p.setOpacity(qMax(.16,1.-std::abs(pos)*.28));
            p.setPen(QColor(i?"#50607e":"#0066e8"));
            p.drawText(QRectF(w*c,h*(2+pos),w,h),Qt::AlignCenter,QString("%1").arg(n,2,10,QChar('0')));
        }
        p.setOpacity(1);p.setPen(QColor("#0869e3"));p.drawText(rect(),Qt::AlignCenter,":");
    }
};

inline bool pickTwoWheels(QWidget *parent,const QString &title,const QString &firstLabel,
                          const QString &secondLabel,int low1,int high1,int value1,
                          int low2,int high2,int value2,int &out1,int &out2) {
    Q_ASSERT(low2==0 && high2==59);
    QDialog dialog(parent,Qt::Dialog|Qt::FramelessWindowHint);
    dialog.setWindowTitle(title);
    dialog.setAttribute(Qt::WA_TranslucentBackground);
    dialog.setFixedSize(420,448);
    auto panel=new QFrame(&dialog);
    panel->setGeometry(dialog.rect());
    panel->setObjectName("wheelPanel");
    panel->setStyleSheet("QFrame#wheelPanel{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 rgba(252,254,255,249),stop:1 rgba(223,234,255,246));border:1px solid white;border-radius:28px} QLabel{background:transparent;color:#566784;font-size:14px} QPushButton{border:0;border-radius:20px;background:white;color:#144274;font-weight:600}QPushButton:focus{border:1px solid #027aff}");
    auto caption=[=](QString text,int x,int y,int w){
        auto l=new QLabel(text,panel);l->setGeometry(x,y,w,30);l->setAlignment(Qt::AlignCenter);return l;
    };
    caption(title,0,19,420)->setStyleSheet("font-size:19px;font-weight:bold;color:#162746");
    caption("滚动或拖动选择",0,50,420);
    caption(firstLabel,26,82,184);caption(secondLabel,210,82,184);
    auto wheel=new TimeWheel(low1,high1,value1,value2,panel);
    wheel->setGeometry(26,120,368,238);
    auto cancel=new QPushButton("取消",panel);
    cancel->setGeometry(26,380,176,44);
    auto ok=new QPushButton("确定",panel);
    ok->setGeometry(218,380,176,44);
    ok->setStyleSheet("background:#087aff;color:white");
    ok->setDefault(true);
    QObject::connect(cancel,&QPushButton::clicked,&dialog,&QDialog::reject);
    QObject::connect(ok,&QPushButton::clicked,&dialog,&QDialog::accept);
    wheel->setFocus();
    if(dialog.exec()!=QDialog::Accepted)return false;
    out1=wheel->value()/60;out2=wheel->value()%60;
    return true;
}
