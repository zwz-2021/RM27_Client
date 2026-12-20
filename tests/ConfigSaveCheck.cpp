#include "config/AppConfig.h"

#include <QCoreApplication>
#include <QFile>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLockFile>
#include <QTemporaryDir>
#include <iostream>
#include <stdexcept>
#ifdef Q_OS_WIN
#include <qt_windows.h>
#endif

using namespace rm27;

namespace {

void require(bool ok, const char *message)
{
    if (!ok) throw std::runtime_error(message);
}

void put(const QString &path, const QByteArray &contents)
{
    QFile file(path);
    require(file.open(QIODevice::WriteOnly) && file.write(contents) == contents.size(), "write fixture");
}

QByteArray get(const QString &path)
{
    QFile file(path);
    require(file.open(QIODevice::ReadOnly), "read fixture");
    return file.readAll();
}

void checkPersonalConfig(const QString &path)
{
    const QByteArray old = R"({
        "mode":"simulation","window":{"title":" 窗口 ","width":1150},
        "mqtt":{"host":"localhost","connectTimeoutMs":750,"port":15558},
        "video":{"bindAddress":"127.0.0.1","port":15334},
        "logging":{"directory":"../log dir"},"simulation":{"intervalMs":215}
    })";
    put(path, old);
    const auto opened = config::loadConfig(path);
    require(opened.config && !opened.revision.isEmpty()
            && opened.config->seat == domain::OperatorSeat::Unspecified
            && opened.config->mqtt.robotId == 1, "legacy configuration");
    const auto saved = config::saveInfantryConfig(path, 103, opened.revision);
    require(saved.config && saved.config->seat == domain::OperatorSeat::Infantry
            && saved.config->mqtt.robotId == 103, "first save");
    QJsonObject expected = QJsonDocument::fromJson(old).object();
    expected.insert("seat", "infantry");
    auto mqtt = expected.value("mqtt").toObject();
    mqtt.insert("robotId", 103);
    expected.insert("mqtt", mqtt);
    require(QJsonDocument::fromJson(get(path)).object() == expected, "unrelated keys changed or inserted");
    const auto reopened = config::loadConfig(path);
    require(reopened.config && reopened.revision == saved.revision
            && reopened.config->seat == domain::OperatorSeat::Infantry
            && reopened.config->mqtt.robotId == 103 && reopened.config->mqtt.port == 15558
            && reopened.config->video.port == 15334 && reopened.config->video.bindAddress == "127.0.0.1",
            "reopened selection differs");
    const auto good = get(path);
    for (const int id : {0, 2, 10, 102, 111, 65536}) {
        const auto invalid = config::saveInfantryConfig(path, id, reopened.revision);
        require(!invalid.config && invalid.error.contains("mqtt.robotId") && get(path) == good,
                "invalid ID altered file");
    }
    const auto stale = config::saveInfantryConfig(path, 4, opened.revision);
    require(!stale.config && stale.error.contains(QStringLiteral("重开")) && get(path) == good,
            "stale client overwrote a newer configuration");
    {
        QLockFile lock(path + ".lock");
        require(lock.tryLock(0), "acquire test lock");
        const auto busy = config::saveInfantryConfig(path, 4, saved.revision);
        require(!busy.config && !busy.error.isEmpty() && get(path) == good, "concurrent writer ignored");
    }
#ifdef Q_OS_WIN
    // Allow reading and writing, but deny replacing the original until the other program closes it.
    HANDLE held = CreateFileW(reinterpret_cast<LPCWSTR>(path.utf16()), GENERIC_READ,
                              FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr, OPEN_EXISTING,
                              FILE_ATTRIBUTE_NORMAL, nullptr);
    require(held != INVALID_HANDLE_VALUE, "hold destination without delete sharing");
    const auto denied = config::saveInfantryConfig(path, 4, saved.revision);
    CloseHandle(held);
    require(!denied.config && denied.error.contains(QStringLiteral("无法保存"))
            && get(path) == good && config::loadConfig(path).revision == saved.revision,
            "failed replacement damaged the previous configuration");
#endif
    const auto retry = config::saveInfantryConfig(path, 4, saved.revision);
    const auto afterRetry = config::loadConfig(path);
    require(retry.config && afterRetry.config && afterRetry.config->mqtt.robotId == 4, "save retry failed");
}

void checkHeavySeat(const QString &path)
{
    using domain::OperatorSeat;
    for (const auto &mode : {QStringLiteral("simulation"), QStringLiteral("official")}) {
        QJsonObject profile{{"mode", mode}, {"seat", "heavy"}};
        put(path, QJsonDocument(profile).toJson());
        const auto defaults = config::loadConfig(path);
        require(defaults.config && defaults.config->seat == OperatorSeat::Heavy
                && defaults.config->mqtt.robotId == 1, "heavy default receiver changed");

        // P-003. Only IDs 1 and 101 match an explicitly configured heavy seat.
        for (int id : {1, 3, 4, 5, 6, 7, 8, 9, 101, 103, 104, 105, 106, 107, 108, 109}) {
            profile.insert("mqtt", QJsonObject{{"robotId", id}});
            profile.insert("seat", "heavy");
            const auto original = QJsonDocument(profile).toJson(QJsonDocument::Compact);
            put(path, original);
            const auto opened = config::loadConfig(path);
            if (id == 1 || id == 101) {
                require(opened.config && opened.config->seat == OperatorSeat::Heavy
                        && opened.config->mqtt.robotId == id && !opened.revision.isEmpty(),
                        "heavy receiver not preserved");
                for (int replacement : {id, 3}) {
                    const auto denied = config::saveInfantryConfig(path, replacement, opened.revision);
                    require(!denied.config && !denied.error.isEmpty() && get(path) == original,
                            "infantry save overwrote a heavy profile");
                }
            } else {
                require(!opened.config && opened.error.contains("mqtt.robotId"),
                        "heavy receiver mismatch accepted or not explained");
            }

            // Receiver IDs never select or upgrade a local seat.
            profile.insert("seat", "infantry");
            put(path, QJsonDocument(profile).toJson());
            const auto infantry = config::loadConfig(path);
            require(infantry.config && infantry.config->seat == OperatorSeat::Infantry
                    && infantry.config->mqtt.robotId == id, "infantry receiver changed seats");
            profile.remove("seat");
            put(path, QJsonDocument(profile).toJson());
            const auto legacy = config::loadConfig(path);
            require(legacy.config && legacy.config->seat == OperatorSeat::Unspecified
                    && legacy.config->mqtt.robotId == id, "receiver ID implicitly selected a seat");
        }
    }
}

void checkCommanderSeat(const QString &path)
{
    using domain::OperatorSeat;
    for (const auto &mode : {QStringLiteral("simulation"), QStringLiteral("official")}) {
        QJsonObject profile{{"mode", mode}, {"seat", "commander"}};
        auto requireInvalidReceiver = [&] {
            put(path, QJsonDocument(profile).toJson());
            const auto opened = config::loadConfig(path);
            require(!opened.config && opened.error.contains("mqtt.robotId"),
                    "commander receiver mismatch accepted or not explained");
        };
        requireInvalidReceiver(); // The default receiver is 1, even for a commander profile.

        // P-007 uses aerial robot IDs, never sentries, old role numbers or operator client IDs.
        const QJsonValue invalidIds[] = {1, 2, 3, 4, 5, 7, 8, 9, 46, 56, 101, 102, 103, 104, 105, 107, 108, 109,
                                         0x0106, 0x016A, "6", "106", true, 6.5, QJsonValue::Null};
        for (const auto &id : invalidIds) {
            profile.insert("mqtt", QJsonObject{{"robotId", id}});
            requireInvalidReceiver();
        }
        for (int id : {6, 106}) {
            profile.insert("mqtt", QJsonObject{{"robotId", id}});
            profile.insert("seat", "commander");
            const auto original = QJsonDocument(profile).toJson(QJsonDocument::Compact);
            put(path, original);
            const auto opened = config::loadConfig(path);
            require(opened.config && opened.config->seat == OperatorSeat::Commander
                    && opened.config->mqtt.robotId == id && !opened.revision.isEmpty(),
                    "commander receiver not preserved");
            for (int replacement : {id, 3}) {
                const auto denied = config::saveInfantryConfig(path, replacement, opened.revision);
                require(!denied.config && denied.error.contains(QStringLiteral("指挥席")) && get(path) == original,
                        "infantry save overwrote a commander profile or failed without explanation");
            }
            profile.insert("seat", "unspecified");
            put(path, QJsonDocument(profile).toJson());
            const auto unspecified = config::loadConfig(path);
            require(unspecified.config && unspecified.config->seat == OperatorSeat::Unspecified
                    && unspecified.config->mqtt.robotId == id, "aerial ID upgraded an unspecified seat");
        }
        const QJsonValue invalidSeats[] = {6, true, QJsonValue::Null, "Commander"};
        for (const auto &seat : invalidSeats) {
            profile.insert("seat", seat);
            put(path, QJsonDocument(profile).toJson());
            const auto opened = config::loadConfig(path);
            require(!opened.config && opened.error.contains("seat"), "invalid commander seat accepted");
        }
    }
}

void checkRejectedSources(const QTemporaryDir &dir)
{
    const QByteArray old = R"({"mode":"official"})";
    for (const QString &name : {QStringLiteral("defaults.json"), QStringLiteral("infantry.EXAMPLE.JSON")}) {
        const QString path = dir.filePath(name);
        put(path, old);
        const auto result = config::saveInfantryConfig(path, 3, config::loadConfig(path).revision);
        require(!config::isEditableConfigPath(path) && !result.config && get(path) == old,
                "template overwritten");
    }
    require(!config::isEditableConfigPath(":/RM27/Client/defaults.json"), "resource writable");
    const QString path = dir.filePath("local.json");
    put(path, old);
    const auto opened = config::loadConfig(path);
    const auto converted = config::saveInfantryConfig(path, 105, opened.revision);
    const auto reopened = config::loadConfig(path);
    require(converted.config && reopened.config && reopened.config->mode == domain::RunMode::Official
            && reopened.config->mqtt.robotId == 105 && reopened.config->video.port == 3334
            && reopened.config->video.bindAddress == "192.168.12.2", "legacy official configuration");
    for (const QByteArray &contents : {QByteArray("{"), QByteArray(R"({"mode":"official","extra":2})"),
                                       QByteArray(R"({"mode":"simulation","video":{"port":65536}})"),
                                       QByteArray(R"({"mode":"simulation","video":{"bindAddress":"localhost"}})"),
                                       QByteArray(R"({"mode":"official","mqtt":{"port":0}})"),
                                       QByteArray(R"({"mode":"official","mqtt":{"extra":2}})")}) {
        put(path, contents);
        const auto invalid = config::saveInfantryConfig(path, 3, converted.revision);
        require(!invalid.config && !invalid.error.isEmpty() && get(path) == contents
                && !config::loadConfig(path).config, "invalid file was overwritten");
    }
    const QByteArray preview = R"({"mode":"preview"})";
    put(path, preview);
    require(!config::saveInfantryConfig(path, 3, config::loadConfig(path).revision).config
            && get(path) == preview, "preview profile overwritten");
}

} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    try {
        QTemporaryDir dir;
        require(dir.isValid(), "temporary directory unavailable");
        checkPersonalConfig(dir.filePath("local.json"));
        checkHeavySeat(dir.filePath("heavy.json"));
        checkCommanderSeat(dir.filePath("commander.json"));
        checkRejectedSources(dir);
        std::cout << "PASS: old and new profiles, ID validation, atomic save/reopen, rejection and retry\n";
    } catch (const std::exception &e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
