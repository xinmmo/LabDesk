#pragma once
#include <QtWidgets>
#include "glass.h"

// “新建风格”对话框：选择背景图、调整 8 项配色和时钟样式，
// 右侧实时预览，确认后把 PNG 和配置一起上传到开发板。
class ThemeEditor final : public QDialog {
    const QStringList keys{"background", "text", "secondary", "accent", "onAccent", "card", "border", "pressed"};
    const QStringList styles{"bold", "mono", "regular", "italic", "serif"};
    QStringList values{"#071727", "#EFF8FF", "#B2C9DC", "#63EAD2", "#062833", "#112C41", "#30506A", "#86BFFF"};
    QList<QPushButton *> swatches;
    QLineEdit *name = new QLineEdit;
    QComboBox *clock = new GlassCombo;
    QLabel *sample = new QLabel, *notice = new QLabel;
    QImage scene;

    // 按当前配色和时钟样式生成 1280×800 的预览图，再缩放到对话框里。
    void render() {
        for (int i = 0; i < values.size(); ++i) {
            auto b = swatches.at(i);
            b->setToolTip(values[i]);
            // 根据颜色明暗自动选择文字颜色，保证色块上的字看得清。
            b->setStyleSheet(
                QString(
                    "QPushButton{background:%1;color:%2;padding:7px 10px;border:1px solid #bfc4cc;border-radius:10px}")
                    .arg(values[i], QColor(values[i]).lightness() > 140 ? "#121316" : "white"));
        }

        QImage screen(1280, 800, QImage::Format_RGB32);
        screen.fill(QColor(values[0]));
        QPainter p(&screen);
        p.setRenderHint(QPainter::Antialiasing);
        if (!scene.isNull())
            p.drawImage(0, 0, scene);

        auto text = [&](int x, int y, QString str, int size, int color, bool bold = false) {
            QFont f("Microsoft YaHei UI");
            f.setPixelSize(size);
            f.setBold(bold);
            p.setFont(f);
            p.setPen(QColor(values[color]));
            p.drawText(x, y, str);
        };
        auto card = [&](QRect rect, int fill) {
            p.setPen(QPen(QColor(values[6]), 2));
            p.setBrush(QColor(values[fill]));
            p.drawRoundedRect(rect, 20, 20);
        };

        // 用示例文字和卡片模拟首页布局。
        text(42, 62, "LabDesk   /   电子实验室", 30, 1, true);
        text(987, 62, "界面预览", 26, 2);
        int style = clock->currentIndex();
        QFont f(style == 1 ? "Consolas" : style == 4 ? "Georgia" : "Segoe UI");
        f.setItalic(style == 3);
        f.setBold(style != 2);
        f.setPixelSize(176);
        p.setFont(f);
        p.setPen(QColor(values[1]));
        p.drawText(42, 270, "10:28");
        text(55, 363, "06 月 12 日    星期五", 33, 1);
        text(52, 460, "24°", 56, 3, true);
        text(260, 454, "晴   ·   湿度 52%", 26, 1);
        card({818, 108, 422, 398}, 5);
        text(846, 162, "我的电脑", 30, 1, true);
        for (int i = 0; i < 3; ++i) {
            text(846, 227 + i * 77, QStringList{"CPU", "GPU", "内存"}[i], 26, 2);
            card({846, 240 + i * 77, 345, 9}, 6);
            card({846, 240 + i * 77, 120 + 60 * i, 9}, 3);
        }
        for (int i = 0; i < 4; ++i) {
            card({40 + i * 303, 692, 290, 79}, i == 3 ? 3 : 5);
            text(128 + i * 303, 742, QStringList{"首页", "元器件", "设备状态", "扫码"}[i], 28, i == 3 ? 4 : 1, true);
        }
        p.end();
        sample->setPixmap(QPixmap::fromImage(screen.scaled(512, 320, Qt::KeepAspectRatio, Qt::SmoothTransformation)));
    }

    void selectImage() {
        auto path = QFileDialog::getOpenFileName(this, "选择不透明背景", {}, "PNG (*.png)");
        if (!path.isEmpty() && loadBackground(path))
            notice->setText("已载入背景，可点击色块调整配色");
    }

public:
    QByteArray png;

    explicit ThemeEditor(QWidget *parent) : QDialog(parent) {
        setWindowTitle("新建风格");
        setFixedWidth(582);
        auto box = new QVBoxLayout(this);
        box->setContentsMargins(18, 15, 18, 15);
        box->setSpacing(10);
        auto top = new QHBoxLayout;
        box->addLayout(top);
        name->setPlaceholderText("风格名称，最多 10 个字");
        name->setMaxLength(10);
        name->setStyleSheet(
            "QLineEdit{background:white;color:#202124;padding:9px;border:1px solid #dedee4;border-radius:10px}");
        top->addWidget(name, 1);
        clock->addItems({"粗体时钟", "等宽时钟", "简约时钟", "斜体时钟", "衬线时钟"});
        clock->setCurrentIndex(1);
        top->addWidget(clock);
        box->addWidget(sample, 0, Qt::AlignCenter);

        // 8 个颜色按钮排成两行四列。
        auto grid = new QGridLayout;
        box->addLayout(grid);
        QStringList labels{"页面底色", "主文字", "次文字", "强调色", "强调色上文字", "卡片", "边框", "按下色"};
        for (int i = 0; i < keys.size(); ++i) {
            auto b = new QPushButton(labels[i]);
            swatches << b;
            grid->addWidget(b, i / 4, i % 4);
            b->setAutoDefault(false);
            connect(b, &QPushButton::clicked, this, [this, i, b] {
                auto c = QColorDialog::getColor(QColor(values[i]), this, b->text());
                if (c.isValid()) {
                    values[i] = c.name();
                    render();
                }
            });
        }

        notice->setTextFormat(Qt::PlainText);
        notice->setWordWrap(true);
        notice->setText("请选择 1280 × 800 背景，或导入主题文件。预览字体以开发板为准。");
        box->addWidget(notice);
        auto row = new QHBoxLayout;
        box->addLayout(row);
        auto bg = new QPushButton("选择背景"), importBtn = new QPushButton("导入主题"),
             save = new QPushButton("创建并上传");
        save->setObjectName("upload");
        row->addWidget(bg);
        row->addWidget(importBtn);
        row->addStretch();
        row->addWidget(save);
        for (auto b : {bg, importBtn, save})
            b->setAutoDefault(false);

        connect(clock, &QComboBox::currentIndexChanged, this, [this] { render(); });
        connect(bg, &QPushButton::clicked, this, &ThemeEditor::selectImage);
        connect(importBtn, &QPushButton::clicked, this, [this] {
            auto path = QFileDialog::getOpenFileName(this, "选择主题说明文件", {}, "theme.json (theme.json)");
            if (!path.isEmpty())
                loadTheme(path);
        });
        connect(save, &QPushButton::clicked, this, [this] {
            if (!validName(name->text().trimmed())) {
                notice->setText("名称以汉字、字母或数字开头，可含空格、短横线和下划线");
                return;
            }
            if (png.isEmpty()) {
                notice->setText("请先选择一张背景图片");
                return;
            }
            accept();
        });
        render();
    }

    // 名称规则与开发板端 theme_profile.py 保持一致。
    static bool validName(const QString &s) {
        static QRegularExpression pattern("^[一-鿿A-Za-z0-9][一-鿿A-Za-z0-9 _-]{0,9}$");
        return pattern.match(s).hasMatch() && s.trimmed() == s;
    }

    // 读取并校验 1280×800 的不透明背景图。
    bool loadBackground(QString path) {
        QFile file(path);
        if (!file.open(QIODevice::ReadOnly) || file.size() > 4194304) {
            notice->setText("请检查 PNG 是否存在且不超过 4 MiB");
            return false;
        }
        QByteArray raw = file.read(4194305);
        QBuffer buffer(&raw);
        buffer.open(QIODevice::ReadOnly);
        QImageReader reader(&buffer, "png");
        reader.setAutoDetectImageFormat(false);
        if (reader.size() != QSize(1280, 800)) {
            notice->setText("背景必须是 1280 × 800 的 PNG");
            return false;
        }
        auto im = reader.read().convertToFormat(QImage::Format_ARGB32);
        if (im.isNull()) {
            notice->setText("图片解码失败");
            return false;
        }
        for (int y = 0; y < im.height(); ++y) {
            auto line = reinterpret_cast<const QRgb *>(im.constScanLine(y));
            for (int x = 0; x < im.width(); ++x)
                if (qAlpha(line[x]) != 255) {
                    notice->setText("背景不能有透明像素");
                    return false;
                }
        }
        scene = im;
        png = raw;
        render();
        return true;
    }

    // 导入同目录下的 theme.json 和 background.png。
    bool loadTheme(QString path) {
        QFile src(path);
        if (!src.open(QIODevice::ReadOnly) || src.size() > 4096) {
            notice->setText("主题文件无法打开或超过 4096 字节");
            return false;
        }
        auto spec = QJsonDocument::fromJson(src.readAll()).object();
        auto colors = spec["colors"].toObject();
        int style = styles.indexOf(spec["clock"].toString());
        if (spec.size() != 5 || spec["version"] != 1 || !validName(spec["name"].toString()) || style < 0 ||
            spec["background"] != "background.png" || colors.size() != keys.size()) {
            notice->setText("主题格式错误，请对照 theme.json 模板");
            return false;
        }
        QStringList incoming;
        for (const auto &key : keys) {
            QString value = colors.value(key).toString();
            if (!QRegularExpression("^#[0-9a-fA-F]{6}$").match(value).hasMatch()) {
                notice->setText(key + " 需要 #RRGGBB 格式的颜色");
                return false;
            }
            incoming << value;
        }
        if (!loadBackground(QFileInfo(path).dir().filePath("background.png")))
            return false;
        name->setText(spec["name"].toString());
        clock->setCurrentIndex(style);
        values = incoming;
        render();
        notice->setText("已载入主题和同目录背景，确认预览后即可创建");
        return true;
    }

    // 生成上传给开发板的主题配置 JSON。
    QJsonObject profile() const {
        QJsonObject colors;
        for (int i = 0; i < keys.size(); ++i)
            colors[keys[i]] = values[i];
        return {{"version", 1},
                {"name", name->text().trimmed()},
                {"clock", styles.at(clock->currentIndex())},
                {"background", "background.png"},
                {"colors", colors}};
    }
};
