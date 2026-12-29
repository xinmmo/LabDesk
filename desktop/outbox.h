#pragma once
#include <QtCore>

// Owned by the UI thread. Commit a new file before changing the in-memory queue.
class Outbox {
    QString path;
    bool readable=true;
    QJsonArray rows;
    bool commit(QJsonArray next) {
        if(!readable)return false;
        QSaveFile f(path);
        auto bytes=QJsonDocument(next).toJson(QJsonDocument::Compact);
        if(!f.open(QIODevice::WriteOnly)||f.write(bytes)!=bytes.size()||!f.commit())return false;
        rows=next;
        return true;
    }
public:
    static QString key(){return QUuid::createUuid().toString(QUuid::Id128);}
    explicit Outbox(QString file):path(file){
        QDir().mkpath(QFileInfo(file).absolutePath());
        QFile f(file);
        if(!f.exists())return;
        if(!f.open(QIODevice::ReadOnly)){readable=false;return;}
        auto doc=QJsonDocument::fromJson(f.readAll());
        readable=doc.isArray();
        rows=doc.array();
        for(auto v:rows)if(v.toObject()["token"].toString().isEmpty())readable=false;
    }
    bool ok()const{return readable;}
    int size()const{return int(rows.size());}
    QJsonObject at(int i)const{return rows.at(i).toObject();}
    int index(QString token)const{
        for(int i=0;i<size();++i)if(at(i)["token"]==token)return i;
        return -1;
    }
    bool replace(int i,QJsonObject cmd={}){
        if(i<0||i>=size())return false;
        auto next=rows;
        if(cmd.isEmpty())next.removeAt(i);else next[i]=cmd;
        return commit(next);
    }
    bool push(QJsonObject cmd){
        auto next=rows;
        cmd["token"]=key();
        if(cmd["op"]=="save"&&cmd["id"].toString().isEmpty()){
            cmd["id"]=key();cmd["create"]=true;
        }
        // Keep a durable end marker behind all currently queued event edits.
        int last=int(next.size())-1;
        bool event=cmd["op"]=="save"||cmd["op"]=="delete"||cmd["op"]=="done";
        if(event&&last>=0&&at(last)["op"]=="finish"&&!at(last)["started"].toBool())
            next.removeAt(last);
        next.append(cmd);
        if(event)next.append(QJsonObject{{"op","finish"},{"token",key()}});
        return commit(next);
    }
    static QJsonObject find(const QJsonObject &data,QString id){
        for(auto v:data["events"].toArray())if(v.toObject()["id"]==id)return v.toObject();
        return {};
    }
    QJsonObject projected(QJsonObject snap)const{
        auto events=snap["events"].toArray();
        for(auto v:rows){
            auto cmd=v.toObject();auto op=cmd["op"].toString();
            if(op=="profile"){
                auto profiles=snap["profiles"].toObject();
                profiles[cmd["name"].toString()]=cmd["cfg"];
                snap["profiles"]=profiles;
                continue;
            }
            if(op!="save"&&op!="done"&&op!="delete")continue;
            int i=0;
            while(i<events.size()&&events.at(i).toObject()["id"]!=cmd["id"])++i;
            if(op=="delete"){if(i<events.size())events.removeAt(i);continue;}
            auto e=i<events.size()?events.at(i).toObject():cmd["base"].toObject();
            e["id"]=cmd["id"];
            if(!e.contains("done"))e["done"]=false;
            if(op=="done")e["done"]=cmd["target"];
            else for(auto k:{"title","kind","date","time"})e[k]=cmd[k];
            if(i<events.size())events[i]=e;else events.append(e);
        }
        snap["events"]=events;
        return snap;
    }
};
