#pragma once
#include <QtNetwork>
#include <QSerialPort>
#include <QSerialPortInfo>
#include <future>
#include "outbox.h"
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <netioapi.h>
#include <iphlpapi.h>
#include <roapi.h>

// 读取 QQ 音乐的 Windows 媒体会话；第三个参数返回控制命令是否成功。
QJsonObject media(bool, QString, bool &);

// 配置文件目录：优先使用程序目录旁的 ../config，找不到配对密钥时回退到源码目录。
inline QString configDir() {
    auto dir = QCoreApplication::applicationDirPath() + "/../config/";
#ifdef PROJECT_CONFIG
    if (!QFile::exists(dir + "monitor.key"))
        return QString(PROJECT_CONFIG "/");
#endif
    return dir;
}

inline QString config(QString name) {
    QFile f(configDir() + name);
    return f.open(QIODevice::ReadOnly) ? QString::fromUtf8(f.readAll()).trimmed() : QString();
}

inline QString boardHost() {
    const auto host = config("board-host.txt");
    return host.isEmpty() ? QStringLiteral(LABDESK_BOARD_HOST) : host;
}

// 一次 CPU 和网络计数采样，用来计算两次采样之间的占用率/速率。
#include "daily_link.h"
#include "transfer.h"
struct Counters {
    quint64 idle = 0, total = 0, in = 0, out = 0;
    qint64 ms = QDateTime::currentMSecsSinceEpoch();

    Counters() {
        FILETIME a{}, b{}, c{};
        GetSystemTimes(&a, &b, &c);
        // FILETIME 拆成高低 32 位，合并成 64 位计数。
        auto ticks = [](FILETIME f) { return (quint64(f.dwHighDateTime) << 32) + f.dwLowDateTime; };
        idle = ticks(a);
        total = ticks(b) + ticks(c);
        PMIB_IF_TABLE2 table = nullptr;
        if (GetIfTable2(&table) == NO_ERROR) {
            for (unsigned i = 0; i < table->NumEntries; i++) {
                auto &r = table->Table[i];
                if (!r.InterfaceAndOperStatusFlags.HardwareInterface)
                    continue;
                in += r.InOctets;
                out += r.OutOctets;
            }
            FreeMibTable(table);
        }
    }
};

// 上位机后台采集线程：CPU/内存/GPU/网络 + QQ 音乐同步。
// 与开发板通信时优先蓝牙串口，失败后再尝试 Wi-Fi 局域网。
class Monitor : public QThread {
    Q_OBJECT
public:
    std::function<bool(QJsonObject)> enqueue;
    bool queueIdle=true;
    static bool bluetoothPort(const QSerialPortInfo &p) {
        wchar_t target[512]={};
        if(QueryDosDeviceW(reinterpret_cast<LPCWSTR>(p.portName().utf16()),target,512))
            return QString::fromWCharArray(target).contains("BthModem",Qt::CaseInsensitive);
        return p.description().contains("Bluetooth",Qt::CaseInsensitive)
            || p.description().contains("蓝牙") || p.manufacturer().contains("Bluetooth",Qt::CaseInsensitive);
    }
    static QString storeDir(){
        if(qApp->property("isolatedData").isValid())return qApp->property("isolatedData").toString()+"/";
        auto group=QCryptographicHash::hash(config("monitor.key").toUtf8(),QCryptographicHash::Sha256).toHex().left(24);
        return QStandardPaths::writableLocation(QStandardPaths::AppLocalDataLocation)+"/paired-"+group+"/";
    }
    std::atomic_bool share{true};
    QMutex mutex;
    QString local,source,sceneRequest;
    bool cancelTransfer=false;
    void transfer(QString path){
        QMutexLocker g(&mutex);
        if(path.isEmpty())cancelTransfer=true;
        else source=path;
    }
    void switchScene(QString name){
        QMutexLocker g(&mutex);
        sceneRequest=name;
    }
    QJsonObject requested;
    QString month = QDate::currentDate().toString("yyyy-MM");
    QJsonObject dailyCommand;
    bool busy=false;
    bool submit(QJsonObject command){
        QMutexLocker g(&mutex);
        if(busy)return false;
        dailyCommand=command;busy=true;
        return true;
    }

    // 界面线程传入开发板设置或播放控制动作。
    void configure(QJsonObject changes) {
        QMutexLocker g(&mutex);
        requested = changes;
    }

    void send(QString action) {
        QMutexLocker g(&mutex);
        local = action;
    }

signals:
    void progress(QString message,bool active);
    void queuedResult(QString op,QString status);
    void dailyReply(QJsonObject reply,bool submitted);
    void preferences(QJsonObject current, bool submitted);
    void updated(QJsonObject stats, QJsonObject song, QString connection);

private:
    Counters prev;
    QJsonObject gpu;

    // 计算两次采样之间的 CPU、内存和网络速率。
    QJsonObject sample() {
        Counters now;
        double dt = qMax<qint64>(1, now.ms - prev.ms) * 1000.;
        MEMORYSTATUSEX m{};
        m.dwLength = sizeof m;
        GlobalMemoryStatusEx(&m);
        auto v = gpu;
        v["cpu"] = now.total > prev.total
                       ? qBound(0., 100. - 100. * (now.idle - prev.idle) / (now.total - prev.total), 100.)
                       : 0.;
        v["mem"] = int(m.dwMemoryLoad);
        v["total"] = m.ullTotalPhys / 1073741824.;
        v["down"] = (now.in - qMin(now.in, prev.in)) / dt;
        v["up"] = (now.out - qMin(now.out, prev.out)) / dt;
        prev = now;
        return v;
    }

    // 调用 nvidia-smi 获取 GPU 利用率和温度；失败时保留空值。
    static QJsonObject readGpu() {
        QJsonObject gpu;
        QProcess p;
        p.setCreateProcessArgumentsModifier([](QProcess::CreateProcessArguments *a) { a->flags |= CREATE_NO_WINDOW; });
        p.start("nvidia-smi", {"--query-gpu=utilization.gpu,temperature.gpu", "--format=csv,noheader,nounits"});
        if (!p.waitForFinished(1400)) {
            p.kill();
            p.waitForFinished(500);
            return {};
        }
        auto vals = p.readLine().trimmed().split(',');
        if (vals.size() == 2 && vals[0].trimmed()!="N/A" && vals[1].trimmed()!="N/A" &&
            vals[0].trimmed().toInt()>=0 && !vals[1].trimmed().isEmpty() && vals[1].trimmed().toInt()>0)
            gpu = {{"gpu", vals[0].toInt()}, {"temp", vals[1].toInt()}};
        return gpu;
    }

    // 通过蓝牙串口发送一行 JSON 并等待一行回复。
    static QJsonObject bluetooth(QSerialPort &s, QString port, QJsonObject data) {
        if (!s.isOpen()) {
            if(!bluetoothPort(QSerialPortInfo(port)))return {};
            s.setPortName(port);
            s.setBaudRate(115200);
            if (!s.open(QIODevice::ReadWrite))
                return {};
        }
        data["feedback"] = true;
        auto line = QJsonDocument(data).toJson(QJsonDocument::Compact) + '\n';
        if (s.write(line) != line.size())
            return {};
        QDeadlineTimer limit(3500);
        while (s.bytesToWrite())
            if (limit.hasExpired() || !s.waitForBytesWritten(int(limit.remainingTime())))
                return {};
        limit = QDeadlineTimer(1300);
        while (!s.canReadLine())
            if (limit.hasExpired() || !s.waitForReadyRead(int(limit.remainingTime())))
                return {};
        return QJsonDocument::fromJson(s.readLine(16384)).object();
    }

    // 通过 Wi-Fi 局域网 HTTP POST 与开发板通信。
    static QJsonObject lan(QNetworkAccessManager &net, QJsonObject data, QString host=boardHost()) {
        QNetworkRequest req(QUrl("http://"+host+":8765/monitor"));
        req.setHeader(QNetworkRequest::ContentTypeHeader, "application/json");
        req.setAttribute(QNetworkRequest::RedirectPolicyAttribute, QNetworkRequest::ManualRedirectPolicy);
        auto reply = net.post(req, QJsonDocument(data).toJson(QJsonDocument::Compact));
        QEventLoop loop;
        connect(reply, &QNetworkReply::finished, &loop, &QEventLoop::quit);
        QTimer::singleShot(1600, reply, &QNetworkReply::abort);
        if (!reply->isFinished())
            loop.exec();
        auto answer = reply->error() == QNetworkReply::NoError ? QJsonDocument::fromJson(reply->readAll()).object()
                                                               : QJsonObject{};
        delete reply;
        return answer;
    }

    void run() override {
        HRESULT init = RoInitialize(RO_INIT_MULTITHREADED);
        QNetworkAccessManager net;
        net.setProxy(QNetworkProxy::NoProxy);
        QSerialPort serial;
        DailyLink daily;
        QString mode = "auto", cid, completed, key = config("monitor.key");
        const bool checkOnly=QCoreApplication::arguments().contains("--link-check");
        std::unique_ptr<Transfer> transfer;
        if(QCoreApplication::arguments().size()==1||QCoreApplication::arguments().contains("--tray"))
            transfer=std::make_unique<Transfer>(storeDir());
        QString scene;
        QDeadlineTimer routesDue(0);
        const auto cable=QCoreApplication::arguments().value(2);
        const bool checkCable=checkOnly&&QHostAddress(cable).isLinkLocal()
            &&QHostAddress(cable).protocol()==QAbstractSocket::IPv4Protocol;
        bool enabled = false, art = false, success = false;
        QDeadlineTimer retry(0), gpuTimer(0);
        std::future<QJsonObject> gpuJob;
        int failures=0;
        QString previousPort;
        QElapsedTimer lastGood;
        bool lanActive=false;

        // 主循环每轮：处理播放命令、采集数据、与开发板交换数据，然后短暂休眠。
        while (!isInterruptionRequested()) {
            QString action;
            QJsonObject changes;
            QJsonObject task;
            QString calendarMonth;
            {
                QMutexLocker g(&mutex);
                action.swap(local);
                changes.swap(requested);
                task.swap(dailyCommand);
                calendarMonth=month;
                if(!sceneRequest.isEmpty()){scene=sceneRequest;sceneRequest.clear();}
                if(transfer){
                    if(cancelTransfer){transfer->stop("已取消");cancelTransfer=false;source.clear();}
                    if(!source.isEmpty()){
                        auto path=source;source.clear();
                        g.unlock();transfer->start(path);
                    }
                }
            }
            bool ok = false;
            if (!action.isEmpty() && share)
                media(false, action, ok);
            if(gpuJob.valid()&&gpuJob.wait_for(std::chrono::milliseconds(0))==std::future_status::ready)
                gpu=gpuJob.get();
            if (gpuTimer.hasExpired()&&!gpuJob.valid()) {
                gpuJob=std::async(std::launch::async,&Monitor::readGpu);
                gpuTimer = QDeadlineTimer(6000);
            }
            auto stats = sample(), data = stats;
            QJsonObject song;
            bool ignored = false;
            if (!checkOnly && share && enabled)
                song = media(art, {}, ignored);
            auto payload = song;
            // 同一首歌不重复发送封面，只发送 cid，开发板会复用已缓存的封面。
            if (payload["cid"].toString() == cid)
                payload.remove("cover");
            data["music"] = payload;
            data["key"] = key;
            data["completed"] = completed;
            data["ok"] = success;
            data["daily"]=daily.request(calendarMonth,task);

            QJsonObject query{{"probe", true}, {"key", key}};
            if(!scene.isEmpty()&&changes.isEmpty())data["settings"]=QJsonObject{{"scene",scene}};
            if(transfer&&transfer->active()&&routesDue.hasExpired())data["routes"]=true;
            if (!changes.isEmpty()) {
                data["settings"] = changes;
                query["settings"] = changes;
                retry = QDeadlineTimer(0);
            }

            QString port = config("bluetooth.txt"), link = "未连接";
            if(previousPort!=port){failures=0;previousPort=port;retry=QDeadlineTimer(0);}
            QJsonObject answer;
            if (serial.isOpen() && (mode == "lan" || port != serial.portName()))
                serial.close();
            bool tryBt = mode != "lan" || changes.value("mode") == "bt" || changes.value("mode") == "auto";
            if(checkCable&&!key.isEmpty()){
                answer=lan(net,data,cable);
            }else if (!key.isEmpty() && tryBt && !port.isEmpty() && retry.hasExpired()) {
                answer = bluetooth(serial, port, mode == "lan" ? query : data);
                if (answer.isEmpty()) {
                    if (serial.isOpen())
                        serial.close();
                    const int delays[]={1000,2000,5000,10000};
                    retry=QDeadlineTimer(delays[qMin(failures,3)]);
                    failures=qMin(4,failures+1);
                } else {
                    failures=0;
                    lanActive=false;
                    link = "蓝牙 · " + port;
                }
            }
            bool probe = mode == "bt" || changes.value("mode") == "bt";
            if (!checkOnly&&answer.isEmpty() && !key.isEmpty() && (mode=="lan"||!changes.isEmpty()||
                    (mode=="auto"&&(port.isEmpty()||lanActive||retry.remainingTime()>1700)))) {
                answer = lan(net, probe ? query : data);
                lanActive=!answer.isEmpty();
                if (!answer.isEmpty())
                    link = probe ? "等待蓝牙" : "Wi-Fi · 局域网";
            }
            if(answer.value("scene").toString()==scene)scene.clear();
            auto result=daily.receive(answer.take("daily").toString());
            if(!answer.isEmpty())lastGood.restart();
            else if(failures)link=QString("蓝牙重连中%1").arg(lastGood.isValid()?QString(" · %1秒前").arg(lastGood.elapsed()/1000):QString());
            if(!task.isEmpty()){QMutexLocker g(&mutex);busy=false;}
            emit dailyReply(result,!task.isEmpty());
            emit preferences(answer, !changes.isEmpty());
            if (answer.contains("mode")) {
                mode = answer["mode"].toString();
                enabled = answer["music"].toBool();
                art = answer["art"].toBool();
                cid = answer["cid"].toString();
                auto cmd = answer["cmd"].toArray();
                if (!checkOnly && link != "等待蓝牙" && share && enabled && cmd.size() == 2 && !cmd[0].toString().isEmpty() &&
                    completed != cmd[0].toString()) {
                    completed = cmd[0].toString();
                    success = false;
                    media(false, cmd[1].toString(), success);
                }
            }
            if (!action.isEmpty() && !ok)
                link += " · 播放器未响应";
            emit updated(stats, song, key.isEmpty() ? "缺少配对文件" : link);
            // 每 100ms 醒一次，共约 1 秒；有界面命令/设置时提前结束等待。
            if(transfer){
                if(transfer->active()){
                    transfer->addresses(answer.value("routes").toArray());
                    if(answer.contains("routes"))routesDue=QDeadlineTimer(15000);
                    transfer->pump(net,key,serial.isOpen()&&link.startsWith("蓝牙"),[&](QJsonObject packet){
                        auto ack=bluetooth(serial,port,{{"key",key},{"probe",true},{"parcel",packet}}).value("parcel").toObject();
                        if(ack.isEmpty())serial.close();
                        return ack;
                    },[&]{
                        QMutexLocker g(&mutex);
                        return isInterruptionRequested()||cancelTransfer||!local.isEmpty()||!requested.isEmpty()||
                               !dailyCommand.isEmpty()||!sceneRequest.isEmpty();
                    });
                }
                emit progress(transfer->status,transfer->active());
            }
            for (int i = 0; i < (transfer&&transfer->active()&&!answer.isEmpty()?2:10) && !isInterruptionRequested(); ++i) {
                msleep(100);
                QMutexLocker g(&mutex);
                if (!source.isEmpty()||cancelTransfer||!sceneRequest.isEmpty()||
                    !local.isEmpty() || !requested.isEmpty() || !dailyCommand.isEmpty() ||
                    (failures&&retry.hasExpired()&&mode!="lan"))
                    break;
            }
        }
        if (SUCCEEDED(init))
            RoUninitialize();
    }
};
