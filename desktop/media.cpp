#include <QtCore>
#include <QImage>
#include <windows.h>
#include <roapi.h>
#include <winstring.h>
#include <objidl.h>

// MinGW 缺少 Windows.Media.Control 的头文件，这里直接按 WinRT 的
// IInspectable ABI 调用。槽位 0..5 是 IUnknown/IInspectable，
// 所有对象都只在 MTA 工作线程上访问。
namespace {
struct Ref {
    void *p = nullptr;
    Ref() = default;
    Ref(const Ref &) = delete;
    ~Ref() {
        if (p)
            static_cast<IUnknown *>(p)->Release();
    }

    // 按虚函数表槽位调用一个返回 HRESULT 的方法。
    template <class... Args> bool invoke(int index, Args... args) const {
        if (!p)
            return false;
        using Method = HRESULT(STDMETHODCALLTYPE *)(void *, Args...);
        return SUCCEEDED(reinterpret_cast<Method>((*static_cast<void ***>(p))[index])(p, args...));
    }

    // 读取 WinRT 的 HSTRING 属性，去掉多余空白并限制长度。
    QString string(int index) const {
        HSTRING s = nullptr;
        if (!invoke(index, &s) || !s)
            return {};
        UINT32 n = 0;
        auto ptr = WindowsGetStringRawBuffer(s, &n);
        auto text = QString::fromWCharArray(ptr, n).simplified().left(160);
        WindowsDeleteString(s);
        return text;
    }

    // 轮询 WinRT 异步操作（AsyncOperation 的槽位 7 是状态，8 是 GetResults）。
    template <class T> bool async(int index, T *value) const {
        static const IID infoId = {0x36, 0, 0, {0xc0, 0, 0, 0, 0, 0, 0, 0x46}};
        Ref op, info;
        if (!invoke(index, &op.p) || !op.p || FAILED(static_cast<IUnknown *>(op.p)->QueryInterface(infoId, &info.p)))
            return false;
        QDeadlineTimer end(1200);
        int state = 0;
        while (info.invoke(7, &state) && state == 0 && !end.hasExpired())
            Sleep(8);
        return state == 1 && op.invoke(8, value);
    }
};

// 把媒体会话的缩略图转换成质量逐步降低的 JPEG Base64，控制上报体积。
QByteArray artwork(const Ref &props) {
    Ref thumb, stream, bytes;
    if (!props.invoke(15, &thumb.p) || !thumb.async(6, &stream.p) || !stream.p)
        return {};
    using Convert = HRESULT(WINAPI *)(IUnknown *, REFIID, void **);
    static auto convert = reinterpret_cast<Convert>(GetProcAddress(
        LoadLibraryExW(L"shcore.dll", nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32), "CreateStreamOverRandomAccessStream"));
    if (!convert || FAILED(convert(static_cast<IUnknown *>(stream.p), IID_IStream, &bytes.p)))
        return {};
    QByteArray src;
    char chunk[16384];
    while (src.size() < 8 * 1024 * 1024) {
        ULONG n = 0;
        if (FAILED(static_cast<IStream *>(bytes.p)->Read(chunk, sizeof chunk, &n)) || !n)
            break;
        src.append(chunk, n);
    }
    auto img = QImage::fromData(src).scaled(256, 256, Qt::KeepAspectRatio, Qt::SmoothTransformation);
    if (img.isNull())
        return {};
    for (int quality : {82, 65, 45, 25}) {
        QByteArray jpg;
        QBuffer out(&jpg);
        out.open(QIODevice::WriteOnly);
        if (img.save(&out, "JPEG", quality) && jpg.size() <= 22500)
            return jpg.toBase64();
    }
    return {};
}
} // namespace

// 读取 QQ 音乐当前歌曲；action 为 play/pause/next/prev 时发送控制命令。
QJsonObject media(bool art, QString action, bool &ok) {
    static const IID factoryId = {0x2050c4ee, 0x11a0, 0x57de, {0xae, 0xd7, 0xc9, 0x7c, 0x70, 0x33, 0x82, 0x45}};
    static const wchar_t name[] = L"Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager";
    HSTRING cls = nullptr;
    WindowsCreateString(name, std::size(name) - 1, &cls);
    Ref factory, manager, sessions;
    RoGetActivationFactory(cls, factoryId, &factory.p);
    WindowsDeleteString(cls);
    unsigned count = 0;
    ok = false;
    if (!factory.async(6, &manager.p) || !manager.invoke(7, &sessions.p) || !sessions.invoke(7, &count))
        return {};

    for (unsigned i = 0; i < count; ++i) {
        Ref s, info, props;
        if (!sessions.invoke(6, i, &s.p))
            continue;
        auto id = s.string(6).toLower();
        if (!id.contains("qqmusic") && !id.contains("qq音乐"))
            continue;

        // 先处理控制命令；命令成功与否通过 ok 返回给调用方。
        static const QHash<QString, int> commands = {{"play", 10}, {"pause", 11}, {"next", 16}, {"prev", 17}};
        if (commands.contains(action)) {
            BYTE result = 0;
            ok = s.async(commands.value(action), &result) && result;
            return {};
        }

        // 读取播放状态和歌曲元数据。
        int status = 0;
        s.invoke(9, &info.p);
        info.invoke(7, &status);
        if (!s.async(7, &props.p))
            continue;
        QString title = props.string(6), artist = props.string(9), album = props.string(10);
        if (title.isEmpty())
            continue;
        QJsonObject song{{"title", title}, {"artist", artist}, {"album", album}, {"playing", status == 4}};

        // 只有歌曲变化时才重新抓取封面，其他轮次复用缓存。
        static QStringList last;
        static QByteArray cover;
        QStringList key{title, artist, album};
        if (!art || last != key)
            cover.clear();
        last = key;
        if (art && cover.isEmpty())
            cover = artwork(props);
        if (!cover.isEmpty()) {
            song["cid"] =
                QString::fromLatin1(QCryptographicHash::hash(cover, QCryptographicHash::Sha256).toHex().left(20));
            song["cover"] = QString::fromLatin1(cover);
        }
        return song;
    }
    return {};
}
