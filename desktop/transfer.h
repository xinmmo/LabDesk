#pragma once
#include <QtNetwork>
#include <QMessageAuthenticationCode>

// Only the monitor thread touches the input file and network replies.
class Transfer {
    QString stateFile, path, host, lastRoute;
    QStringList routes;
    QFile file;
    QJsonObject meta;
    int offset=-1, nextRoute=0;
    QDeadlineTimer retry{0};
    QDateTime modified;
    bool save() {
        QSaveFile f(stateFile);
        QByteArray raw=QJsonDocument(QJsonObject{{"path",path},{"sha",meta["sha"]}}).toJson();
        return f.open(QIODevice::WriteOnly)&&f.write(raw)==raw.size()&&f.commit();
    }
    QJsonObject http(QNetworkAccessManager &net,QString ip,QJsonObject data,const QByteArray &key){
        QNetworkRequest req(QUrl("http://"+ip+":8765/desktop/parcel"));
        req.setHeader(QNetworkRequest::ContentTypeHeader,"application/json");
        req.setAttribute(QNetworkRequest::RedirectPolicyAttribute,QNetworkRequest::ManualRedirectPolicy);
        data["nonce"]=QUuid::createUuid().toString();
        auto body=QJsonDocument(data).toJson(QJsonDocument::Compact);
        auto mac=[&](QByteArray bytes){return QMessageAuthenticationCode::hash(bytes,key,QCryptographicHash::Sha256).toHex();};
        req.setRawHeader("X-Sign",mac(body));
        auto rep=net.post(req,body);
        QEventLoop loop;
        QObject::connect(rep,&QNetworkReply::finished,&loop,&QEventLoop::quit);
        QTimer::singleShot(data.contains("sha")?2400:400,rep,&QNetworkReply::abort);
        if(!rep->isFinished())loop.exec();
        auto obj=rep->error()==QNetworkReply::NoError?QJsonDocument::fromJson(rep->read(4096)).object():QJsonObject{};
        delete rep;
        auto raw=obj["reply"].toString().toUtf8();
        if(mac(QCryptographicHash::hash(body,QCryptographicHash::Sha256)+raw)!=obj["sign"].toString().toLatin1())return {};
        return QJsonDocument::fromJson(raw).object();
    }
public:
    QString status;
    explicit Transfer(QString dir){
        QDir().mkpath(dir);
        stateFile=dir+"transfer.json";
        QFile f(stateFile);
        if(f.open(QIODevice::ReadOnly)){
            auto saved=QJsonDocument::fromJson(f.readAll()).object();
            f.close();
            if(!saved["path"].toString().isEmpty())start(saved["path"].toString(),saved["sha"].toString());
        }
    }
    bool active()const{return file.isOpen();}
    void stop(QString message){
        file.close();
        status=message;
        path.clear();
        QFile::remove(stateFile);
    }
    void start(QString source,QString expected={}){
        if(active())return;
        path=source;
        QFileInfo info(path);
        int maxSize=QStringList{"txt","md","markdown"}.contains(info.suffix().toLower())?2:128;
        if(!info.isFile()||info.size()<1||info.size()>maxSize*1024*1024){
            stop("文件不可用，单文件上限 "+QString::number(maxSize)+" MB");return;
        }
        file.setFileName(path);
        QCryptographicHash hash(QCryptographicHash::Sha256);
        modified=info.lastModified();
        if(!file.open(QIODevice::ReadOnly)||!hash.addData(&file)){
            stop("无法读取文件");return;
        }
        QString sha=QString::fromLatin1(hash.result().toHex());
        if(!expected.isEmpty()&&sha!=expected){stop("原文件已改变，请重新选择");return;}
        meta={{"name",info.fileName()},{"size",int(info.size())},{"sha",sha}};
        offset=-1;
        retry=QDeadlineTimer(0);
        host.clear();
        status="正在连接 · "+info.fileName();
        if(!save())stop("无法保存续传任务");
    }
    void addresses(QJsonArray ips){
        for(auto item:ips){
            QHostAddress a(item.toString());
            if(a.protocol()==QAbstractSocket::IPv4Protocol && (a.isLinkLocal()||a.isPrivateUse())&&!routes.contains(a.toString()))
                routes.prepend(a.toString());
        }
        if(!routes.contains("labdesk.local"))routes.append("labdesk.local");
    }
    template<typename Bluetooth,typename Pending>
    void pump(QNetworkAccessManager &net,const QString &key,bool bt,Bluetooth send,Pending pending){
        if(!active()||key.isEmpty())return;
        if(QFileInfo(path).lastModified()!=modified){stop("文件已改变，请重新发送");return;}
        QDeadlineTimer slice(720);
        if(host.isEmpty()&&retry.hasExpired()&&!routes.isEmpty()){
            auto ip=routes[nextRoute++%routes.size()];
            if(http(net,ip,{},key.toUtf8())["ready"].toBool())host=ip;
            retry=QDeadlineTimer(3500);
        }
        while(!slice.hasExpired()&&!pending()){
            bool lan=!host.isEmpty();
            if(!lan&&!bt){status="等待恢复连接 · "+file.fileName().section('/',-1);break;}
            auto packet=meta;
            if(offset>=0){
                if(!file.seek(offset)){stop("不能定位文件");break;}
                auto chunk=file.read(lan?262144:12288);
                if(chunk.isEmpty()){stop("读取失败");break;}
                packet["at"]=offset;
                packet["data"]=QString::fromLatin1(chunk.toBase64());
            }
            auto reply=lan?http(net,host,packet,key.toUtf8()):send(packet);
            if(reply.isEmpty()){
                host.clear();
                offset=-1;
                status="等待恢复连接";
                if(lan&&bt)continue;
                break;
            }
            if(reply.contains("error")){stop(reply["error"].toString());break;}
            offset=reply["offset"].toInt(-1);
            auto name=meta["name"].toString();
            if(reply["done"].toBool()){stop("已送达 · "+name);break;}
            if(offset<0||offset>=file.size()){stop("板端进度无效");break;}
            status=QString("%1  %2% · %3").arg(lan?"局域网":"蓝牙").arg(100LL*offset/file.size()).arg(name);
        }
    }
};
