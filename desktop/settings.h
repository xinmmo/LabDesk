#pragma once
#include "monitor.h"
#include <QtWidgets>
#include <shlobj.h>

// 开机自启使用当前用户的“启动”文件夹快捷方式，不写注册表。
// 启动项文件：%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\LabDesk Monitor.lnk
inline QString loginShortcut() {
    wchar_t path[MAX_PATH] = {};
    if (FAILED(SHGetFolderPathW(nullptr, CSIDL_STARTUP, nullptr, 0, path)))
        return {};
    return QDir(QString::fromWCharArray(path)).filePath("LabDesk Monitor.lnk");
}

// 关闭自启时，把快捷方式移到这里保存：%LOCALAPPDATA%\LabDesk\...
inline QString savedLoginShortcut() {
    return QStandardPaths::writableLocation(QStandardPaths::AppLocalDataLocation) + "/LabDesk Monitor.lnk.disabled";
}

// 判断文件是否存在；GetFileAttributesW 也能识别隐藏/系统文件。
inline bool loginFileExists(QString path) {
    return !path.isEmpty() &&
           GetFileAttributesW(QDir::toNativeSeparators(path).toStdWString().c_str()) != INVALID_FILE_ATTRIBUTES;
}

// 切换自启：enable 时把备份 .lnk 移入启动文件夹，否则移回备份位置。
// 只移动现有快捷方式，不创建或重写 .lnk 文件本身。
inline bool setLoginShortcut(const QString &path, bool enabled, QString saved = savedLoginShortcut()) {
    if (path.isEmpty())
        return false;
    if (!QDir().mkpath(QFileInfo(saved).absolutePath()))
        return false;
    auto from = QDir::toNativeSeparators(enabled ? saved : path).toStdWString();
    auto to = QDir::toNativeSeparators(enabled ? path : saved).toStdWString();
    return MoveFileExW(from.c_str(), to.c_str(), MOVEFILE_COPY_ALLOWED) != 0;
}

// “设备设置”弹窗：电脑通信方式、天气地区、语音助手、两端登录自启动。
class DeviceSettings final : public QWidget {
    Monitor &worker;
    QButtonGroup modes, locations;
    QStringList keys{"auto", "bt", "lan"};
    QLineEdit *city, *voiceKey = new QLineEdit;
    QLabel *forecast, *message, *voiceNote = new QLabel, *api = new QLabel;
    QPushButton *save, *voiceApply = new QPushButton("应用语音设置"), *keyApply = new QPushButton("更新密钥");
    QComboBox *voiceMode = new GlassCombo, *voiceModel = new GlassCombo;
    QJsonObject initial, pending, daily;
    bool edited = false, dailyOnline = false, voiceDirty = false;
    int dailyRev = -1;
    QString prefsPath=Monitor::storeDir()+"device.json";
    bool delivering=false,conflictOpen=false;
    bool persistSettings(const QJsonObject &desired){
        QJsonObject snapshot;
        for(auto k:{"autostart","mode","city"})if(initial.contains(k))snapshot[k]=initial[k];
        auto bytes=QJsonDocument(QJsonObject{{"base",snapshot},{"desired",desired}}).toJson();
        QSaveFile f(prefsPath);
        return f.open(QIODevice::WriteOnly)&&f.write(bytes)==bytes.size()&&f.commit();
    }
    QString dailyPending;
    QCheckBox *pc = new MusicSwitch, *rk = new MusicSwitch;
    QString shortcut = loginShortcut();

    void updateVoiceButtons() {
        voiceMode->setEnabled(!daily.isEmpty());
        voiceModel->setEnabled(!daily.isEmpty() && voiceMode->currentIndex() == 0);
        voiceKey->setEnabled(dailyOnline);
        voiceApply->setEnabled(!daily.isEmpty() && voiceDirty && dailyPending.isEmpty());
        keyApply->setEnabled(dailyOnline && dailyPending.isEmpty() &&
                             voiceKey->text().trimmed().length() >= 12);
    }

    // 语音设置走加密日常助手协议；这里只接收当前状态，不把密钥写进普通设置包。
    void refreshVoice(QJsonObject answer, bool submitted) {
        if (answer.contains("data"))
            daily = answer["data"].toObject();
        dailyRev = answer.value("rev").toInt(-1);
        dailyOnline = dailyRev >= 0 && daily.value("rev").toInt(-2) == dailyRev;
        if (!daily.isEmpty()) {
            if (!voiceDirty) {
                QSignalBlocker blockMode(voiceMode), blockModel(voiceModel);
                auto voice = daily["voice"].toObject();
                voiceMode->setCurrentIndex(qMax(0, voiceMode->findData(voice["asr"].toString("local"))));
                voiceModel->setCurrentIndex(qMax(0, voiceModel->findData(voice["localModel"].toString("auto"))));
            }
            auto available = daily["voiceAvailable"].toObject();
            voiceNote->setText(QString("本地轻量模型 %1  ·  Vosk 小模型 %2  ·  DeepSeek API 会把本次录音上传到云端识别")
                                   .arg(available.value("light").toBool() ? "已安装" : "未安装")
                                   .arg(available.value("small").toBool() ? "已安装" : "未安装"));
            api->setText(daily["configured"].toBool() ? "DeepSeek · 已配置" : "DeepSeek · 未配置");
        } else {
            voiceNote->setText("等待开发板连接");
        }
        if (submitted && !dailyPending.isEmpty()) {
            auto error = answer.value("error").toString();
            if(error.isEmpty() && answer.isEmpty()) error="暂未收到终端确认，请检查连接";
            if (dailyPending == "voice") {
                if (error.isEmpty()) {
                    voiceDirty = false;
                    message->setText("语音设置已保存");
                } else
                    message->setText(error);
            } else if (dailyPending == "key") {
                if (error.isEmpty()) {
                    voiceKey->clear();
                    message->setText("DeepSeek 密钥已更新");
                } else
                    message->setText(error);
            }
            dailyPending.clear();
        }
        updateVoiceButtons();
    }

    void applyVoice() {
        QJsonObject cmd{{"op", "voice"}, {"asr", voiceMode->currentData().toString()},
                        {"localModel", voiceModel->currentData().toString()}, {"rev", dailyRev}};
        if (!worker.enqueue || !worker.enqueue(cmd)) {
            message->setText("无法保存语音设置");
            return;
        }
        voiceDirty=false;
        message->setText("语音设置已保存到本机，待同步");
        updateVoiceButtons();
    }

    void applyKey() {
        auto value = voiceKey->text().trimmed();
        if (value.length() < 12)
            return;
        if (!dailyOnline) {
            message->setText("开发板未连接，无法更新密钥");
            return;
        }
        if (!worker.submit({{"op", "secret"}, {"value", value}, {"rev", dailyRev}})) {
            message->setText("正在同步，请稍后重试");
            return;
        }
        dailyPending = "key";
        message->setText("正在等待开发板确认…");
        updateVoiceButtons();
    }

    // 收到开发板回传的设置：更新界面，并检查提交的设置是否已生效。
    void refresh(QJsonObject answer, bool submitted) {
        if(conflictOpen)return;
        rk->setEnabled(answer.value("autostart").isBool()||initial.contains("autostart"));
        if(submitted)delivering=false;
        if(!pending.isEmpty()&&answer.contains("city")&&!delivering){
            QJsonObject delta;
            bool conflict=false;
            for(auto it=pending.begin();it!=pending.end();++it){
                if(it.value()==answer.value(it.key()))continue;
                if(initial.contains(it.key())&&initial.value(it.key())!=answer.value(it.key()))conflict=true;
                delta[it.key()]=it.value();
            }
            if(conflict){
                message->setText("设置冲突，请打开设置核对");
                if(!isVisible())return;
                conflictOpen=true;
                auto choice=QMessageBox::question(this,"设置冲突","是否保留电脑修改？选否将使用板端设置。\n"+QString::fromUtf8(QJsonDocument(delta).toJson()));
                conflictOpen=false;
                if(choice!=QMessageBox::Yes)delta={};
            }
            if(delta.isEmpty()){
                initial=answer;
                if(!persistSettings({})){message->setText("清理本地记录失败");return;}
                pending={};edited=false;save->setEnabled(true);
                message->setText("板端设置已同步");
            }else{
                if(delta.size()>1)delta.remove("mode");
                if(delta.contains("mode")&&!worker.queueIdle)return;
                if(submitted){message->setText("保存未确认，等待重试");return;}
                delivering=true;worker.configure(delta);return;
            }
        }
        if (!answer.contains("city")) {
            forecast->setText("等待开发板连接");
            return;
        }
        auto error = answer["weatherError"].toString();
        auto area = answer["weatherCity"].toString();
        forecast->setText(!error.isEmpty() ? "天气 · " + error : area.isEmpty() ? "天气 · 正在定位" : "天气 · " + area);
        if (edited || !pending.isEmpty())
            return;
        bool changed=initial["mode"]!=answer["mode"]||initial["city"]!=answer["city"]||initial["autostart"]!=answer["autostart"];
        initial = answer;
        if(changed&&pending.isEmpty())persistSettings({});
        rk->setChecked(answer.value("autostart").toBool());
        auto idx = keys.indexOf(answer["mode"].toString());
        if (idx >= 0)
            modes.button(idx)->setChecked(true);
        auto region = answer["city"].toString();
        locations.button(region.isEmpty() ? 0 : 1)->setChecked(true);
        if (city->text() != region)
            city->setText(region);
    }

    // 保存本机 Windows 启动项，并把开发板设置差异发送给 worker。
    void apply() {
        if (!dailyPending.isEmpty()) {
            message->setText("请等待开发板确认语音设置或密钥");
            return;
        }
        if (voiceDirty || !voiceKey->text().trimmed().isEmpty()) {
            message->setText("请先应用语音设置或更新密钥");
            return;
        }
        if (pc->isEnabled() && pc->isChecked() != loginFileExists(shortcut)) {
            if (!setLoginShortcut(shortcut, pc->isChecked())) {
                message->setText("无法更新 Windows 启动项");
                return;
            }
        }
        if (!edited) {
            edited=false; message->setText("设置已保存");
            return;
        }
        auto selected = modes.checkedId();
        if (selected < 0)
            return;
        QString region = locations.checkedId() == 0 ? QStringLiteral("") : city->text().trimmed();
        if (locations.checkedId() == 1 && region.isEmpty()) {
            message->setText("请填写城市或地区名称");
            city->setFocus();
            return;
        }
        if (initial.contains("autostart") && rk->isChecked() != initial.value("autostart").toBool())
            pending["autostart"] = rk->isChecked();
        if (keys[selected] != initial.value("mode").toString("auto"))
            pending["mode"] = keys[selected];
        if (region != initial.value("city").toString() ||
            (!initial.value("weatherError").toString().isEmpty() && initial.value("weatherError") != "正在更新"))
            pending["city"] = region;
        if (pending.isEmpty()) {
            edited=false; message->setText("设置已保存");
            return;
        }
        if(!persistSettings(pending)){pending={};message->setText("无法写入本机，修改未保存");return;}
        save->setEnabled(false);
        message->setText("已保存到本机，等待同步");
    }

public:
    DeviceSettings(QWidget *parent, Monitor &monitor) : QWidget(parent), worker(monitor) {
        setWindowTitle("LabDesk · 设备设置");
        setStyleSheet(R"(
            QDialog {background:transparent}
            QLabel {color:#50505a;font-size:14px}
            QLabel#heading {color:#1d1d1f;font-size:18px;font-weight:600}
            QPushButton {border-radius:12px;background:white;padding:7px 12px;color:#35353b;font-size:14px}
            QPushButton:hover {background:#e6ecf6}
            QPushButton:checked {background:#deedff;color:#005cbd;border:1px solid #84baff}
            QPushButton#save {background:#0071e3;color:white}
            QPushButton:disabled {background:#e5e5ea;color:#8c8c92}
            QLineEdit {background:white;padding:6px;border-radius:12px;border:1px solid #d9d9df}
            QLineEdit:focus {border:1px solid #007aff}
            QLineEdit:disabled {color:#8c8c92;background:#ececf1}
            QComboBox {background:white;padding:6px 8px;border-radius:12px;border:1px solid #d9d9df;font-size:14px}
            QComboBox:disabled {color:#8c8c92;background:#ececf1}
            QComboBox::drop-down {border:none;width:24px}
        )");
        auto outer = new QVBoxLayout(this);
        outer->setContentsMargins(0,0,0,10);outer->setSpacing(12);
        auto layout=glassCard(outer);
        // 创建一组互斥的选择按钮，并返回按钮组。
        auto section = [&](QString title, QButtonGroup &group, QStringList names) {
            auto heading = new QLabel(title);
            heading->setObjectName("heading");

            auto row = new QHBoxLayout;
            layout->addLayout(row);row->addWidget(heading);row->addStretch();
            for (int i = 0; i < names.size(); i++) {
                auto b = new QPushButton(names[i]);
                b->setCheckable(true);
                b->setAutoDefault(false);
                group.addButton(b, i);
                row->addWidget(b);
            }
            group.button(0)->setChecked(true);
            connect(&group, &QButtonGroup::idClicked, this, [this] {
                edited = true;
                message->clear();
            });
        };
        section("电脑通信", modes, {"自动", "仅蓝牙", "Wi-Fi 局域网"});
        auto note = new QLabel("自动模式优先蓝牙。使用局域网时，请确保两端在同一网络。");
        note->setWordWrap(true);
        layout->addWidget(note);
        layout->addSpacing(6);
        section("天气地区", locations, {"自动定位", "手动设置"});
        city = new QLineEdit;
        city->setObjectName("city");
        city->setMaxLength(60);
        city->setEnabled(false);
        city->setPlaceholderText("输入城市或地区，例如 杭州");
        auto weatherRow=new QHBoxLayout;
        layout->addLayout(weatherRow);weatherRow->addWidget(city,1);
        connect(locations.button(1), &QAbstractButton::toggled, city, &QWidget::setEnabled);
        connect(city, &QLineEdit::textEdited, this, [this] {
            edited = true;
            message->clear();
        });
        forecast = new QLabel("等待开发板连接");
        forecast->setTextFormat(Qt::PlainText);
        forecast->setWordWrap(true);
        weatherRow->addWidget(forecast,1);

        // 语音识别设置和 DeepSeek 密钥从“专注与提醒”移到这里。
        layout=glassCard(outer);
        auto voiceHeading = new QLabel("语音助手");
        voiceHeading->setObjectName("heading");
        layout->addWidget(voiceHeading);
        auto voiceRow = new QHBoxLayout;
        voiceRow->addWidget(new QLabel("语音识别"));
        voiceMode->addItem("本地模型", "local");
        voiceMode->addItem("DeepSeek API", "deepseek");
        voiceMode->setToolTip("DeepSeek API 会把本次录音上传到云端识别");
        voiceRow->addWidget(voiceMode, 1);
        voiceRow->addWidget(new QLabel("本地模型"));
        voiceModel->addItem("自动（优先轻量）", "auto");
        voiceModel->addItem("轻量 Paraformer", "light");
        voiceModel->addItem("Vosk 小模型", "small");
        voiceModel->setToolTip("轻量 Paraformer 约 82MB；Vosk 小模型作为兼容回退");
        voiceRow->addWidget(voiceModel, 1);
        voiceApply->setObjectName("voiceApply");
        voiceRow->addWidget(voiceApply);
        layout->addLayout(voiceRow);
        voiceNote->setText("等待开发板连接");
        voiceNote->setTextFormat(Qt::PlainText);
        voiceNote->setWordWrap(true);
        layout->addWidget(voiceNote);
        auto keyRow = new QHBoxLayout;
        api->setText("DeepSeek · 未配置");
        keyRow->addWidget(api);
        voiceKey->setEchoMode(QLineEdit::Password);
        voiceKey->setPlaceholderText("仅保存到 RK 端");
        voiceKey->setMaxLength(512);
        voiceKey->setObjectName("deepseekKey");
        keyRow->addWidget(voiceKey, 1);
        keyApply->setObjectName("keyApply");
        keyRow->addWidget(keyApply);
        layout->addLayout(keyRow);

        // 自启动开关分两端：pc 只改本机启动文件夹，rk 通过协议远程设置。
        layout=glassCard(outer);
        layout->parentWidget()->setMaximumHeight(112);
        auto heading = new QLabel("登录后自动启动");
        heading->setObjectName("heading");
        layout->addWidget(heading);
        auto startup = new QHBoxLayout;
        pc->setText("Windows 上位机");rk->setText("RK3566 终端");startup->setSpacing(46);
        startup->addWidget(pc);
        startup->addWidget(rk);
        layout->addLayout(startup);
        rk->setEnabled(false);
        connect(rk, &QCheckBox::clicked, this, [this] {
            edited = true;
            message->clear();
        });

        auto bottom = new QHBoxLayout;
        outer->addLayout(bottom);
        message = new QLabel;
        message->setWordWrap(true);
        bottom->addWidget(message, 1);
        auto done = new QPushButton("撤销修改");
        done->setAutoDefault(false);
        bottom->addWidget(done);
        save = new QPushButton("保存");
        save->setObjectName("save");
        save->setDefault(true);
        bottom->addWidget(save);
        connect(done,&QPushButton::clicked,this,[this]{
            edited=voiceDirty=false;voiceKey->clear();
            pc->setChecked(loginFileExists(shortcut));
            refresh(initial,false);
            refreshVoice({{"rev",dailyRev},{"data",daily}},false);
            message->clear();
        });
        connect(save, &QPushButton::clicked, this, &DeviceSettings::apply);
        connect(voiceApply, &QPushButton::clicked, this, &DeviceSettings::applyVoice);
        connect(keyApply, &QPushButton::clicked, this, &DeviceSettings::applyKey);
        connect(voiceMode, &QComboBox::currentIndexChanged, this, [this](int) {
            voiceDirty = true;
            message->clear();
            updateVoiceButtons();
        });
        connect(voiceModel, &QComboBox::currentIndexChanged, this, [this](int) {
            voiceDirty = true;
            message->clear();
            updateVoiceButtons();
        });
        connect(voiceKey, &QLineEdit::textChanged, this, [this] { updateVoiceButtons(); });
        connect(&worker, &Monitor::preferences, this, &DeviceSettings::refresh);
        connect(&worker, &Monitor::dailyReply, this, &DeviceSettings::refreshVoice);
        connect(&worker,&Monitor::queuedResult,this,[this](QString op,QString text){
            if(op=="voice")message->setText("语音设置 · "+text);
        });
        QDir().mkpath(Monitor::storeDir());
        QFile file(prefsPath);
        if(file.open(QIODevice::ReadOnly)){
            auto state=QJsonDocument::fromJson(file.readAll()).object();
            auto base=state["base"].toObject(),desired=state["desired"].toObject();
            for(auto k:desired.keys())base[k]=desired[k];
            initial=base;
            refresh(base,false);
            initial=state["base"].toObject();pending=desired;
            if(!pending.isEmpty()){save->setEnabled(false);message->setText("已保存到本机，待同步");}
        }
        updateVoiceButtons();
    }

    // 打开设置前读取本机启动项状态；没有 .lnk 时禁用 Windows 复选框。
    void openWith(QJsonObject current) {
        if(!property("initialized").toBool())pc->setChecked(loginFileExists(shortcut));
        setProperty("initialized",true);
        pc->setEnabled(!shortcut.isEmpty() && (pc->isChecked() || QFile::exists(savedLoginShortcut())));
        if (!edited && pending.isEmpty()) {
            message->clear();
            refresh(current, false);
        }

    }
};
