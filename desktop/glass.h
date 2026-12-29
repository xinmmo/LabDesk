#pragma once
#include <QtWidgets>

class GlassComboRow final : public QStyledItemDelegate {
    QComboBox *combo;
public:
    explicit GlassComboRow(QComboBox *owner):QStyledItemDelegate(owner),combo(owner){}
    QSize sizeHint(const QStyleOptionViewItem &opt,const QModelIndex &idx) const override {
        auto size=QStyledItemDelegate::sizeHint(opt,idx);
        return {size.width()+42,qMax(38,size.height()+10)};
    }
    void paint(QPainter *p,const QStyleOptionViewItem &opt,const QModelIndex &idx) const override {
        p->save();
        p->setRenderHint(QPainter::Antialiasing);
        bool current=idx.row()==combo->currentIndex();
        bool hot=opt.state&(QStyle::State_Selected|QStyle::State_MouseOver);
        auto row=opt.rect.adjusted(5,2,-5,-2);
        p->setPen(Qt::NoPen);
        p->setBrush(current?QColor("#dcecff"):hot?QColor("#edf4fd"):QColor("#f9fbff"));
        p->drawRoundedRect(row,8,8);
        QColor ink=current?QColor("#0968ce"):QColor("#213b60");
        if(!(opt.state&QStyle::State_Enabled))ink=QColor("#8295ad");
        p->setPen(ink);
        auto font=opt.font;
        font.setWeight(current?QFont::DemiBold:QFont::Medium);
        p->setFont(font);
        auto label=row.adjusted(11,0,-29,0);
        p->drawText(label,Qt::AlignVCenter|Qt::AlignLeft,
                    p->fontMetrics().elidedText(idx.data().toString(),Qt::ElideRight,label.width()));
        if(current){
            p->setPen(QPen(ink,2,Qt::SolidLine,Qt::RoundCap,Qt::RoundJoin));
            p->translate(row.right()-16,row.center().y());
            p->drawPolyline(QPolygon{{-5,0},{-2,3},{5,-4}});
        }
        p->restore();
    }
};

class GlassCombo final : public QComboBox {
public:
    explicit GlassCombo(QWidget *parent=nullptr):QComboBox(parent) {
        auto list=new QListView;
        list->setFrameShape(QFrame::NoFrame);
        list->setMouseTracking(true);
        list->setHorizontalScrollBarPolicy(Qt::ScrollBarAlwaysOff);
        list->setStyleSheet("QListView{background:#f9fbff;border:0;outline:none;padding:4px 0;}");
        setView(list);
        setItemDelegate(new GlassComboRow(this));
        setCursor(Qt::PointingHandCursor);
        setStyleSheet("QComboBox{padding-right:30px;}QComboBox::drop-down{border:0;width:28px;background:transparent;}"
                      "QComboBox::down-arrow{image:none;width:0;height:0;}");
    }
    void showPopup() override {
        QComboBox::showPopup();
        auto panel=view()->window();
        if(panel==window())return;
        QPainterPath path;
        path.addRoundedRect(panel->rect(),11,11);
        panel->setMask(QRegion(path.toFillPolygon().toPolygon()));
        update();
    }
    void hidePopup() override {
        QComboBox::hidePopup();
        update();
    }
protected:
    void paintEvent(QPaintEvent *event) override {
        QComboBox::paintEvent(event);
        QPainter p(this);
        p.setRenderHint(QPainter::Antialiasing);
        p.setPen(QPen(QColor("#44628a"),1.6,Qt::SolidLine,Qt::RoundCap,Qt::RoundJoin));
        p.translate(width()-16,height()/2);
        if(view()->isVisible())p.scale(1,-1);
        p.drawPolyline(QPolygon{{-4,-2},{0,2},{4,-2}});
    }
};

// 山景底图只在窗口尺寸变化时重新采样，所有卡片共用同一层。
inline QPixmap landscape(QSize size) {
    QImage scene(250,175,QImage::Format_RGB32);
    QPainter p(&scene);
    p.scale(.25,.25);
    p.setRenderHint(QPainter::Antialiasing);
    QLinearGradient sky(0,0,970,170);
    sky.setColorAt(0,QColor("#8cbfff"));sky.setColorAt(.49,QColor("#dfedff"));
    sky.setColorAt(.79,QColor("#ffe6e4"));sky.setColorAt(1,QColor("#ffbcae"));
    p.fillRect(QRect(0,0,1000,700),sky);
    p.setPen(Qt::NoPen);p.setBrush(QColor("#fff9dd"));p.drawEllipse(QPoint(855,169),35,35);
    auto hill=[&](QPainterPath path,const char *a,const char *b,const char *c){
        QLinearGradient g(0,150,1000,440);
        g.setColorAt(0,QColor(a));g.setColorAt(.53,QColor(b));g.setColorAt(1,QColor(c));
        path.lineTo(1050,750);path.lineTo(-50,750);path.closeSubpath();p.fillPath(path,g);
    };
    QPainterPath farHill(QPointF(-40,130));
    farHill.cubicTo(245,323,450,156,730,234);farHill.cubicTo(834,268,895,149,1050,125);
    hill(farHill,"#5a99fa","#c2ceff","#bd83e8");
    QPainterPath mid(QPointF(-40,178));
    mid.cubicTo(205,159,304,269,448,323);mid.cubicTo(731,428,769,208,1050,200);
    hill(mid,"#71aaff","#e3efff","#8390ff");
    QPainterPath nearHill(QPointF(-50,355));
    nearHill.cubicTo(200,120,347,331,620,436);nearHill.cubicTo(832,504,980,474,1050,326);
    hill(nearHill,"#327de8","#a8d6ff","#b5aaff");
    QPainterPath front(QPointF(-40,648));
    front.cubicTo(287,227,530,806,1050,528);
    hill(front,"#8298fc","#9daefa","#afabff");
    p.end();
    return QPixmap::fromImage(scene.scaled(75,53,Qt::IgnoreAspectRatio,Qt::SmoothTransformation)
        .scaled(size,Qt::IgnoreAspectRatio,Qt::SmoothTransformation));
}

inline QVBoxLayout *glassCard(QBoxLayout *parent,int stretch=0,QString id="panel"){
    auto w=new QFrame;
    w->setObjectName(id);
    parent->addWidget(w,stretch);
    auto box=new QVBoxLayout(w);
    box->setContentsMargins(20,16,20,16);
    box->setSpacing(8);
    return box;
}

inline QIcon glyph(ushort code,QColor color=QColor("#213b60")){
    QPixmap pix(64,64);pix.fill(Qt::transparent);
    QPainter p(&pix);QFont f("Segoe Fluent Icons");f.setPixelSize(55);
    p.setFont(f);p.setPen(color);p.drawText(pix.rect(),Qt::AlignCenter,QString(QChar(code)));
    return QIcon(pix);
}

inline QPixmap reminderSymbol(bool water) {
    QPixmap icon(48,48);
    icon.fill(Qt::transparent);
    QPainter p(&icon);
    p.setRenderHint(QPainter::Antialiasing);
    p.scale(2,2);
    p.setPen(QPen(Qt::white,1.8,Qt::SolidLine,Qt::RoundCap,Qt::RoundJoin));
    if(water){
        QPainterPath drop({12,2});
        drop.cubicTo(9,7,5,10,5,15);
        drop.cubicTo(5,24,19,24,19,15);
        drop.cubicTo(19,10,15,7,12,2);
        p.drawPath(drop);
    }else{
        p.drawEllipse(QPoint(14,4),2,2);
        p.drawPolyline(QPolygon{{4,13},{6,10},{12,8},{16,12},{20,12}});
        p.drawPolyline(QPolygon{{12,8},{10,14},{15,17},{17,22}});
        p.drawPolyline(QPolygon{{10,14},{8,19},{4,22}});
    }
    return icon;
}

class FocusDial final: public QWidget {
    double remaining=1;
    QString value="—";
public:
    FocusDial(){setFixedSize(162,162);}
    void display(int seconds,int total){
        remaining=qBound(0.,double(seconds)/qMax(1,total),1.);
        value=seconds<0?"—":QString("%1:%2").arg(seconds/60,2,10,QChar('0')).arg(seconds%60,2,10,QChar('0'));
        update();
    }
    QString digits()const{return value;}
    void paintEvent(QPaintEvent *) override{
        QPainter p(this);p.setRenderHint(QPainter::Antialiasing);
        QRectF r(6,6,150,150);
        p.setPen(QPen(QColor(255,255,255,210),9));p.setBrush(QColor(255,255,255,130));p.drawEllipse(r);
        p.setPen(QPen(QColor("#147bff"),9,Qt::SolidLine,Qt::RoundCap));p.drawArc(r,90*16,-qRound(5760*remaining));
        QFont f("Segoe UI");f.setWeight(QFont::DemiBold);f.setPixelSize(value.size()>5?33:39);
        p.setFont(f);p.setPen(QColor("#162544"));p.drawText(rect().translated(0,-10),Qt::AlignCenter,value);
        f.setPixelSize(13);f.setWeight(QFont::Normal);p.setFont(f);p.setPen(QColor("#4f6483"));
        p.drawText(rect().translated(0,25),Qt::AlignCenter,"剩余时间");
    }
};
