#pragma once
#include <QtWidgets>

// 自定义的“同步音乐与控制”开关，绘制成 iOS 风格的滑动开关。
class MusicSwitch final : public QCheckBox {
public:
    MusicSwitch() : QCheckBox("同步音乐与控制") {
        setCursor(Qt::PointingHandCursor);
        setFixedHeight(32);
    }

    // 让文字和右侧开关占用同一行。
    QSize sizeHint() const override {
        return {fontMetrics().horizontalAdvance(text()) + 60, 32};
    }

    QSize minimumSizeHint() const override {
        return sizeHint();
    }

    // 整个控件区域都可点击，而不仅是小圆点。
    bool hitButton(const QPoint &pt) const override {
        return rect().contains(pt);
    }

    void paintEvent(QPaintEvent *) override {
        QPainter p(this);
        p.setRenderHint(QPainter::Antialiasing);
        p.setPen(QColor("#52525b"));
        p.drawText(rect(), Qt::AlignLeft | Qt::AlignVCenter, text());

        // 焦点框、开关底色和白色滑块。
        p.setPen(hasFocus() ? QPen(QColor("#007aff"), 1) : QPen(Qt::NoPen));
        p.setBrush(QColor(isChecked() ? "#30b862" : "#c6c7ce"));
        p.drawRoundedRect(QRectF(width() - 46, 3, 45, 26), 13, 13);
        p.setPen(Qt::NoPen);
        p.setBrush(Qt::white);
        p.drawEllipse(QRectF(width() - (isChecked() ? 25 : 44), 5, 22, 22));
    }
};

// 首页的专辑封面控件，没有封面时绘制渐变色和音符占位。
class Album final : public QWidget {
    QPixmap image;
    QString previous;

public:
    Album() {
        setFixedSize(164, 164);
        setStyleSheet("background:transparent");
    }

    // 只在封面数据变化时重新解码，避免每次刷新都做 Base64 解码。
    bool setArt(const QString &encoded) {
        if (previous == encoded)
            return false;
        previous = encoded;
        image = QPixmap();
        if (!encoded.isEmpty())
            image.loadFromData(QByteArray::fromBase64(encoded.toLatin1()));
        update();
        return true;
    }
    QColor tint()const{
        if(image.isNull())return QColor("#345473");
        auto avg=image.toImage().scaled(1,1,Qt::IgnoreAspectRatio,Qt::SmoothTransformation).pixelColor(0,0);
        return QColor::fromHsl(qMax(0,avg.hslHue()),qMin(130,avg.hslSaturation()),85);
    }

    void paintEvent(QPaintEvent *) override {
        QPainter p(this);
        p.setRenderHints(QPainter::Antialiasing | QPainter::SmoothPixmapTransform);
        QRectF bounds = QRectF(rect()).adjusted(.5, .5, -.5, -.5);
        p.setPen(Qt::NoPen);
        if (!image.isNull()) {
            // 等比例放大图片并按圆角裁剪。
            const qreal scale = qMax(bounds.width() / image.width(), bounds.height() / image.height());
            p.translate((width() - image.width() * scale) / 2, (height() - image.height() * scale) / 2);
            p.scale(scale, scale);
            p.setBrush(QBrush(image));
            p.drawRoundedRect(p.worldTransform().inverted().mapRect(bounds), 30 / scale, 30 / scale);
            p.resetTransform();
        } else {
            QLinearGradient g(0, 0, 164, 164);
            g.setColorAt(0, QColor("#ff8697"));
            g.setColorAt(1, QColor("#ec2855"));
            p.setBrush(g);
            p.drawRoundedRect(bounds, 30, 30);
            QFont f("Segoe UI Symbol");
            f.setPixelSize(76);
            p.setFont(f);
            p.setPen(Qt::white);
            p.drawText(rect(), Qt::AlignCenter, "♫");
        }
        // 最后画一圈很淡的描边，让封面与背景分开。
        p.setBrush(Qt::NoBrush);
        p.setPen(QColor(0, 0, 0, 18));
        p.drawRoundedRect(bounds, 30, 30);
    }
};

// 根据播放/暂停、上/下一首和音量动作生成矢量图标。
inline QIcon transportIcon(QString action) {
    QPixmap pix(96, 96);
    pix.fill(Qt::transparent);
    QPainter p(&pix);
    p.setRenderHint(QPainter::Antialiasing);
    p.scale(4, 4);
    p.setPen(Qt::NoPen);
    p.setBrush(action == "播放" || action == "暂停" ? Qt::white : QColor("#202126"));

    if (action == "播放")
        p.drawPolygon(QPolygonF{{6, 2}, {22, 12}, {6, 22}});
    else if (action == "暂停") {
        for (int x : {5, 14})
            p.drawRoundedRect(QRectF(x, 3, 5, 18), 1.5, 1.5);
    } else if (action.startsWith("音量")) {
        // 喇叭主体 + 加号或减号。
        p.drawPolygon(QPolygonF{{1, 9}, {6, 9}, {12, 4}, {12, 20}, {6, 15}, {1, 15}});
        p.drawRoundedRect(QRectF(14, 11, 10, 2), 1, 1);
        if (action.endsWith("＋"))
            p.drawRoundedRect(QRectF(18, 7, 2, 10), 1, 1);
    } else {
        // 上一首用两个向左三角，下一首用两个向右三角。
        if (action == "上一首") {
            p.translate(24, 0);
            p.scale(-1, 1);
        }
        for (int x : {2, 12})
            p.drawPolygon(QPolygonF{{qreal(x), 4}, {qreal(x + 11), 12}, {qreal(x), 20}});
    }
    p.end();
    return QIcon(pix);
}

// 把按钮设置成纯图标按钮，并根据动作名调整尺寸。
inline void setControl(QPushButton *b, QString action) {
    if (b->accessibleName() == action)
        return;
    b->setAccessibleName(action);
    b->setToolTip(action);
    b->setText({});
    b->setIcon(transportIcon(action));
    b->setIconSize(QSize(23, 23));
    b->setCursor(Qt::PointingHandCursor);
    bool main = action == "播放" || action == "暂停";
    b->setFixedSize(main ? 54 : 44, main ? 54 : 44);
}
