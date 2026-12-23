// Android has no D-Bus: these behave as Qt's own classes do when no bus is reachable.
#pragma once
#include <QtCore/QObject>
#include <QtCore/QString>
#include <QtCore/QVariant>

class QDBusVariant {
public:
    QDBusVariant() = default;
    explicit QDBusVariant(const QVariant &value) : m_value(value) {}
    QVariant variant() const { return m_value; }
    void setVariant(const QVariant &value) { m_value = value; }
private:
    QVariant m_value;
};
Q_DECLARE_METATYPE(QDBusVariant)

class QDBusMessage {
public:
    static QDBusMessage createMethodCall(const QString &, const QString &, const QString &, const QString &) { return {}; }
    QDBusMessage &operator<<(const QVariant &) { return *this; }
};

template <typename T>
class QDBusReply {
public:
    QDBusReply() = default;
    QDBusReply(const QDBusMessage &) {}
    bool isValid() const { return false; }
    T value() const { return T(); }
    operator T() const { return T(); }
};

class QDBusConnectionInterface {
public:
    QDBusReply<bool> isServiceRegistered(const QString &) const { return {}; }
};

class QDBusConnection {
public:
    static QDBusConnection sessionBus() { return {}; }
    static QDBusConnection systemBus() { return {}; }
    bool isConnected() const { return false; }
    QDBusConnectionInterface *interface() const { return nullptr; }
    bool connect(const QString &, const QString &, const QString &, const QString &, QObject *, const char *) { return false; }
    bool disconnect(const QString &, const QString &, const QString &, const QString &, QObject *, const char *) { return false; }
    QDBusMessage call(const QDBusMessage &) const { return {}; }
};
