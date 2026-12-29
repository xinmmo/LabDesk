#pragma once
#include <bcrypt.h>

// Separate pairing key. Never put a DeepSeek token into the legacy settings packet.
class DailyLink {
    QByteArray secret, nonce, chunks;
    QString collecting;
    int known=-1, target=-1, part=0;
    QByteArray crypt(QByteArray src,QByteArray iv,QByteArray aad,bool encrypt) {
        if(secret.size()!=32||iv.size()!=12||(!encrypt && src.size()<16))return {};
        BCRYPT_ALG_HANDLE alg=nullptr;
        BCRYPT_KEY_HANDLE key=nullptr;
        if(BCryptOpenAlgorithmProvider(&alg,BCRYPT_AES_ALGORITHM,nullptr,0))return {};
        QByteArray tag=encrypt?QByteArray(16,0):src.right(16);
        if(!encrypt)src.chop(16);
        QByteArray buf(src.size(),0);
        BCRYPT_AUTHENTICATED_CIPHER_MODE_INFO info;
        BCRYPT_INIT_AUTH_MODE_INFO(info);
        auto bytes=[](QByteArray &b){return reinterpret_cast<PUCHAR>(b.data());};
        info.pbNonce=bytes(iv);info.cbNonce=12;
        info.pbAuthData=bytes(aad);info.cbAuthData=aad.size();
        info.pbTag=bytes(tag);info.cbTag=16;
        DWORD size=0;
        auto status=BCryptSetProperty(alg,BCRYPT_CHAINING_MODE,(PUCHAR)BCRYPT_CHAIN_MODE_GCM,sizeof(BCRYPT_CHAIN_MODE_GCM),0);
        if(!status)status=BCryptGenerateSymmetricKey(alg,&key,nullptr,0,bytes(secret),32,0);
        if(!status)status=(encrypt?BCryptEncrypt:BCryptDecrypt)(key,bytes(src),src.size(),&info,nullptr,0,bytes(buf),buf.size(),&size,0);
        if(key)BCryptDestroyKey(key);
        BCryptCloseAlgorithmProvider(alg,0);
        if(status || size!=buf.size())return {};
        return encrypt?buf+tag:buf;
    }
public:
    DailyLink(){
        QFile f(configDir()+"daily.key");
        if(f.open(QIODevice::ReadOnly))secret=f.readAll();
    }
    QString request(QString month,QJsonObject cmd){
        if(collecting!=month){known=target=-1;part=0;chunks.clear();collecting=month;}
        nonce.resize(12);
        if(BCryptGenRandom(nullptr,(PUCHAR)nonce.data(),12,BCRYPT_USE_SYSTEM_PREFERRED_RNG))return {};
        QJsonObject req{{"known",known},{"month",month},{"target",target},{"chunk",part},{"cmd",cmd}};
        auto enc=crypt(QJsonDocument(req).toJson(QJsonDocument::Compact),nonce,"LabDesk/request",true);
        return enc.isEmpty()?QString():QString::fromLatin1((nonce+enc).toBase64());
    }
    QJsonObject receive(QString value){
        auto raw=QByteArray::fromBase64(value.toLatin1());
        auto out=QJsonDocument::fromJson(crypt(raw.mid(12),raw.left(12),nonce,false)).object();
        if(out.isEmpty())return {};
        int rev=out["rev"].toInt();
        if(out.contains("body")){
            int n=out["chunk"].toInt();
            if(!n){part=0;target=rev;chunks.clear();}
            if(n!=part || rev!=target){part=0;target=-1;known=-1;return {};}
            chunks+=out.take("body").toString().toLatin1();
            part++;
            if(!out["more"].toBool()){
                auto doc=QJsonDocument::fromJson(qUncompress(QByteArray::fromBase64(chunks))).object();
                part=0;chunks.clear();
                if(doc.isEmpty()){known=-1;return {};}
                out["data"]=doc;known=rev;
            }
        }
        return out;
    }
};
