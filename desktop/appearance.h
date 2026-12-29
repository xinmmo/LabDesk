#pragma once
#include "monitor.h"
#include "theme_editor.h"
#include <QtWidgets>

// 外观操作走上位机配对通道 /desktop/art，不使用元器件库的网页访问码。
using ArtSelector = GlassCombo;

// “外观与宠物”窗口：查看/上传背景、创建自建风格和宠物、切换当前外观。
class AppearanceDialog final : public QDialog {
    QNetworkAccessManager net;
    QComboBox *kind = new ArtSelector, *slot = new ArtSelector, *action = new ArtSelector;
    QLabel *preview = new QLabel, *hint = new QLabel, *result = new QLabel;
    QPushButton *select = new QPushButton("选择 PNG"), *upload = new QPushButton("上传更新"),
                *undo = new QPushButton("撤销上次更新"), *reset = new QPushButton("恢复内置"),
                *refresh = new QPushButton("刷新");
    QJsonObject catalog;
    QPushButton *create = new QPushButton("＋ 新建风格");
    QPushButton *newPet = new QPushButton("＋ 新建宠物"), *apply = new QPushButton("应用到开发板");
    QLineEdit *petName = new QLineEdit;
    bool adding = false;
    ThemeEditor *editor = nullptr;
    QByteArray file;
    QImage image;
    QTimer clock;
    int tick = 0;
    bool busy = false;

    bool pet() const {
        return kind->currentIndex() == 1;
    }

    QString group() const {
        return pet() ? "pet" : "theme";
    }

    QJsonObject model() const {
        return catalog.value(group()).toObject();
    }

    QJsonObject item() const {
        return slot->currentData().toJsonObject();
    }

    // 根据当前模式（浏览/新建/上传）、是否忙碌和所选槽位启用/隐藏按钮。
    void controls() {
        bool ready = !busy && slot->currentIndex() >= 0;
        bool editable = slot->currentIndex() >= 5;
        bool active = ready && slot->currentIndex() == model()["active"].toInt();
        create->setEnabled(!busy && !adding);
        newPet->setEnabled(!busy);
        newPet->setText(adding ? "取消新建" : "＋ 新建宠物");
        petName->setVisible(adding);
        petName->setEnabled(!busy);
        slot->setVisible(!adding);
        kind->setEnabled(!busy && !adding);
        slot->setEnabled(ready);
        refresh->setEnabled(!busy && !adding);
        apply->setVisible(!adding);
        apply->setEnabled(ready && !active);
        apply->setText(active ? "已应用" : "应用到开发板");
        reset->setText("恢复原图");
        select->setVisible(adding || editable);
        upload->setVisible(adding || editable);
        upload->setText(adding ? "创建并上传" : "上传更新");
        select->setEnabled(!busy);
        upload->setEnabled(!busy && !file.isEmpty());
        undo->setVisible(!adding && editable);
        reset->setVisible(!adding && editable);
        undo->setEnabled(ready && item()["undo"].toBool());
        reset->setEnabled(ready && item()["custom"].toBool());
        preview->setVisible(!file.isEmpty());
        hint->setText(adding || editable ? (pet() ? "透明 PNG · 8 列 × 6 行 · 512 × 384 或 1024 × 768 · 最大 4 MiB"
                                                  : "不透明 PNG · 1280 × 800 · 最大 4 MiB · 只更新所选风格的背景")
                                         : "内置风格和宠物只读。选择后应用，或点击上方按钮新建。");
        QTimer::singleShot(0, this, [this] { adjustSize(); });
    }

    // 清空当前预览状态，但保留定时器以外的成员。
    void clear() {
        clock.stop();
        file.clear();
        image = QImage();
        tick = 0;
        preview->setText(pet() ? "选择透明动作图，逐行动画预览" : "选择首页背景，预览控件占用区域");
        action->hide();
        result->clear();
        controls();
    }

    // 用开发板返回的目录填充槽位下拉框；index<0 时选中当前使用项。
    void populate(int index = -1) {
        QSignalBlocker block(slot);
        slot->clear();
        const auto list = model()["slots"].toArray();
        int active = model()["active"].toInt();
        for (int i = 0; i < list.size(); ++i) {
            auto v = list[i].toObject();
            QString name = v["label"].toString();
            name += i >= 5 ? " · 自建" : " · 内置";
            if (i == active)
                name += " · 当前";
            slot->addItem(name, QVariant::fromValue(v));
        }
        slot->setCurrentIndex(index < 0 ? active : index);
        clear();
    }

    // 定时刷新宠物动作预览的当前帧。
    void frame() {
        if (image.isNull() || !pet())
            return;
        int row = action->currentIndex(), n = image.width() / 8;
        int col = (tick++ / ((row == 0 || row == 2) ? 2 : 1)) % 8;
        auto tile = image.copy(col * n, row * n, n, n);
        preview->setPixmap(QPixmap::fromImage(tile.scaled(256, 256, Qt::IgnoreAspectRatio, Qt::FastTransformation)));
    }

    // 在背景图上叠加虚线框，标出首页各控件占用的区域。
    void showScene() {
        QImage layer = image;
        QPainter p(&layer);
        p.setPen(QPen(Qt::white, 2, Qt::DashLine));
        p.setBrush(QColor(18, 26, 48, 90));
        QFont f = font();
        f.setPixelSize(24);
        p.setFont(f);
        auto zone = [&](QRect box, QString text) {
            p.drawRect(box);
            p.drawText(box, Qt::AlignCenter, text);
        };
        zone({40, 22, 1200, 55}, "顶部状态");
        zone({42, 87, 750, 237}, "时钟");
        zone({55, 326, 610, 62}, "日期");
        zone({49, 405, 676, 88}, "天气");
        zone({40, 510, 487, 148}, "音乐");
        zone({548, 433, 275, 230}, "宠物");
        zone({818, 108, 422, 398}, "电脑监控");
        zone({40, 692, 1199, 79}, "底部导航");
        p.end();
        preview->setPixmap(QPixmap::fromImage(layer.scaled(544, 340, Qt::KeepAspectRatio, Qt::SmoothTransformation)));
    }

    // 读取并校验本地 PNG；宠物图检查 48 帧都有透明背景和可见角色。
    void loadFile(QString path) {
        clear();
        QFile src(path);
        if (!src.open(QIODevice::ReadOnly) || src.size() > 4194304) {
            result->setText("请检查文件权限和大小，最大 4 MiB");
            return;
        }
        QByteArray raw = src.read(4194305);
        QBuffer buf(&raw);
        buf.open(QIODevice::ReadOnly);
        QImageReader reader(&buf, "png");
        reader.setAutoDetectImageFormat(false);
        QSize size = reader.size();
        if (pet() ? (size != QSize(512, 384) && size != QSize(1024, 768)) : size != QSize(1280, 800)) {
            result->setText("PNG 尺寸不符，请按上方规格导出");
            return;
        }
        image = reader.read().convertToFormat(QImage::Format_ARGB32);
        if (image.isNull()) {
            result->setText("无法读取 PNG");
            return;
        }
        bool empty[48] = {}, visible[48] = {};
        for (int y = 0; y < image.height(); ++y) {
            auto line = reinterpret_cast<const QRgb *>(image.constScanLine(y));
            for (int x = 0; x < image.width(); ++x) {
                int n = pet() ? image.width() / 8 : 1;
                int i = pet() ? 8 * (y / n) + x / n : 0;
                int alpha = qAlpha(line[x]);
                if (!pet() && alpha != 255) {
                    result->setText("背景不能含透明像素");
                    return;
                }
                if (alpha)
                    visible[i] = true;
                else
                    empty[i] = true;
            }
        }
        if (pet()) {
            for (int i = 0; i < 48; ++i)
                if (!empty[i] || !visible[i]) {
                    result->setText(QString("第 %1 行第 %2 帧缺少透明背景或角色").arg(i / 8 + 1).arg(i % 8 + 1));
                    return;
                }
            action->show();
            action->setCurrentIndex(0);
            frame();
            clock.start(125);
        } else
            showScene();
        file = raw;
        controls();
        result->setText(QFileInfo(path).fileName() + " · 仅本地预览，尚未上传");
    }

    // 组装并发送外观请求；op 为 list/create/upload/reset/undo/activate。
    void request(QString op) {
        if (busy)
            return;
        int index = slot->currentIndex();
        bool listing = op == "list", creating = op == "create", newAnimal = creating && adding,
             activating = op == "activate";
        QJsonObject data{{"op", op}};
        if (newAnimal) {
            QString name = petName->text().trimmed();
            if (!ThemeEditor::validName(name)) {
                result->setText("请填写宠物名称，限 1–10 个字符，以汉字、字母或数字开头");
                return;
            }
            data["kind"] = "pet";
            data["name"] = name;
            data["png"] = QString::fromLatin1(file.toBase64());
        } else if (creating) {
            data["kind"] = "theme";
            data["profile"] = editor->profile();
            data["png"] = QString::fromLatin1(editor->png.toBase64());
        } else if (activating) {
            if (!file.isEmpty()) {
                result->setText("请先上传预览图，或点刷新放弃本地预览");
                return;
            }
            data["kind"] = group();
            data["slot"] = item()["id"];
        } else if (!listing) {
            if (index < 5)
                return;
            QString verb = op == "upload" ? "上传并替换" : op == "undo" ? "撤销上次更新" : reset->text();
            if (QMessageBox::question(this, "确认更新", verb + " · " + slot->currentText() + "？") != QMessageBox::Yes)
                return;
            data["kind"] = group();
            data["slot"] = item()["id"];
            data["revision"] = item()["revision"];
            if (op == "upload")
                data["png"] = QString::fromLatin1(file.toBase64());
        }

        auto key = config("monitor.key").toUtf8();
        if (key.isEmpty()) {
            result->setText("缺少上位机配对文件");
            return;
        }
        busy = true;
        controls();
        result->setText(listing ? "正在读取开发板素材…" : "正在更新开发板…");

        QNetworkRequest req(QUrl("http://"+boardHost()+":8765/desktop/art"));
        req.setHeader(QNetworkRequest::ContentTypeHeader, "application/json");
        req.setAttribute(QNetworkRequest::RedirectPolicyAttribute, QNetworkRequest::ManualRedirectPolicy);
        req.setRawHeader("X-Monitor", key);
        auto reply = net.post(req, QJsonDocument(data).toJson(QJsonDocument::Compact));
        QTimer::singleShot(30000, reply, &QNetworkReply::abort);
        connect(reply, &QNetworkReply::finished, this, [this, reply, index, listing, creating, newAnimal, activating] {
            busy = false;
            reply->deleteLater();
            auto response = QJsonDocument::fromJson(reply->readAll()).object();
            if (reply->error() != QNetworkReply::NoError || !response.contains("theme") || !response.contains("pet")) {
                result->setText(response.value("error").toString("连接失败，请检查同一局域网、配对和开发板版本后刷新"));
                controls();
                return;
            }
            catalog = response;
            if (creating) {
                adding = false;
                kind->setCurrentIndex(newAnimal ? 1 : 0);
                populate(response["created"].toInt());
                result->setText("已创建「" + item()["label"].toString() + "」。点击「应用到开发板」即可切换。");
                if (!newAnimal) {
                    editor->deleteLater();
                    editor = nullptr;
                }
                return;
            }
            populate(listing ? -1 : index);
            if (activating)
                result->setText(index == model()["active"].toInt() ? "已应用「" + item()["label"].toString() + "」"
                                                                   : "未确认切换，请刷新");
            else if (!listing)
                result->setText(index == model()["active"].toInt() ? "已更新，请查看开发板首页"
                                                                   : "已更新，可点击「应用到开发板」切换");
            else
                result->setText("选择风格或宠物可独立切换。若在开发板上更改过，请点刷新。");
        });
    }

public:
    explicit AppearanceDialog(QWidget *w) : QDialog(w) {
        setWindowTitle("LabDesk · 外观与宠物");
        setFixedWidth(640);
        net.setProxy(QNetworkProxy::NoProxy);
        setStyleSheet(R"(
          QDialog{background:#f5f5f7}
          QComboBox,QPushButton{background:white;border:1px solid #e1e3e9;border-radius:10px;padding:9px 13px;font-size:14px}
          QComboBox{padding-right:24px;color:#1d1d1f}
          QComboBox::drop-down{border:none;width:24px}
          QComboBox::down-arrow{width:0;height:0}
          QComboBox QAbstractItemView{background:white;color:#1d1d1f;selection-background-color:#dcecff;selection-color:#005cbd}
          QPushButton:hover{background:#e7effb}
          QLineEdit{background:white;padding:10px;border:1px solid #cbd5e3;border-radius:10px}
          QPushButton#upload,QPushButton#apply{background:#0071e3;color:white}
          QPushButton:disabled,QPushButton#upload:disabled,QPushButton#apply:disabled{background:#e8e8ec;color:#686872}
          QLabel{font-size:14px;color:#565660}
          QLabel#canvas{background:#222b3e;color:#edf3ff;border-radius:16px}
        )");

        auto box = new QVBoxLayout(this);
        box->setContentsMargins(22, 18, 22, 18);
        box->setSpacing(12);
        auto top = new QHBoxLayout;
        box->addLayout(top);
        kind->addItems({"风格", "宠物"});
        top->addWidget(create);
        top->addWidget(newPet);
        top->addStretch();
        top->addWidget(refresh);
        auto picker = new QHBoxLayout;
        box->addLayout(picker);
        petName->setPlaceholderText("宠物名称，最多 10 个字");
        petName->setMaxLength(10);
        picker->addWidget(kind);
        picker->addWidget(slot, 1);
        picker->addWidget(petName, 1);
        picker->addWidget(apply);
        apply->setObjectName("apply");
        for (auto b : {create, newPet, refresh, apply, select, undo, reset, upload})
            b->setAutoDefault(false);

        connect(apply, &QPushButton::clicked, this, [this] { request("activate"); });
        connect(newPet, &QPushButton::clicked, this, [this] {
            adding = !adding;
            kind->setCurrentIndex(1);
            populate();
            if (adding) {
                petName->clear();
                petName->setFocus();
            }
        });
        connect(create, &QPushButton::clicked, this, [this] {
            if (!editor)
                editor = new ThemeEditor(this);
            if (editor->exec() == QDialog::Accepted)
                request("create");
        });

        box->addWidget(hint);
        preview->setObjectName("canvas");
        preview->setFixedSize(596, 350);
        preview->setAlignment(Qt::AlignCenter);
        box->addWidget(preview);
        action->addItems({"待机", "行走", "睡眠", "触摸", "扫码", "入库成功"});
        auto row = new QHBoxLayout;
        box->addLayout(row);
        row->addWidget(select);
        row->addWidget(action);
        row->addStretch();
        row->addWidget(undo);
        row->addWidget(reset);
        row->addWidget(upload);
        upload->setObjectName("upload");
        result->setTextFormat(Qt::PlainText);
        result->setWordWrap(true);
        result->setMinimumHeight(32);
        box->addWidget(result);

        connect(kind, &QComboBox::currentIndexChanged, this, [this] { populate(); });
        connect(slot, &QComboBox::currentIndexChanged, this, [this] { clear(); });
        connect(action, &QComboBox::currentIndexChanged, this, [this] {
            tick = 0;
            frame();
        });
        connect(&clock, &QTimer::timeout, this, &AppearanceDialog::frame);
        connect(select, &QPushButton::clicked, this, [this] {
            auto path = QFileDialog::getOpenFileName(this, "选择素材", {}, "PNG (*.png)");
            if (!path.isEmpty())
                loadFile(path);
        });
        connect(refresh, &QPushButton::clicked, this, [this] { request("list"); });
        connect(upload, &QPushButton::clicked, this, [this] { request(adding ? "create" : "upload"); });
        connect(undo, &QPushButton::clicked, this, [this] { request("undo"); });
        connect(reset, &QPushButton::clicked, this, [this] { request("reset"); });
        connect(this, &QDialog::finished, this, [this] { clock.stop(); });
        populate();
    }

    // 打开窗口时放弃本地预览并重新读取开发板目录。
    void start() {
        if (!busy) {
            adding = false;
            clear();
        }
        open();
        request("list");
    }
};
