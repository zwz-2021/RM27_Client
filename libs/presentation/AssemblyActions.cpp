#include "ClientViewModel.h"

#include "DecimalInput.h"

namespace rm27::presentation {
namespace {

enum class Intent { Check, Submit };

struct AssemblyForm {
    const QString &context;
    const QString &previousId;
    const QString &action;
    int difficulty;
    bool verified;
    bool cooperationVerified;
    const QString &timeMs;
};

QString applyAssemblyForm(application::ClientSession &session, const AssemblyForm &form, Intent intent)
{
    const auto generation = form.context.toULongLong();
    const auto previous = form.previousId.toULongLong();
    if (!generation || form.context != QString::number(generation) || form.previousId != QString::number(previous)) {
        return QStringLiteral("请在当前装配会话重新核对。");
    }
    const auto difficulty = static_cast<unsigned>(form.difficulty);
    const auto timeMs = decimalInput(form.timeMs);
    if (!form.timeMs.trimmed().isEmpty() && !timeMs) {
        return QStringLiteral("比赛已用毫秒须填写非负十进制整数。");
    }
    if (form.action == QStringLiteral("start")) {
        if (timeMs) {
            return QStringLiteral("开始装配时请清除失败或战亡时刻。");
        }
        // 开始前同一次核实覆盖装配区激活和对方优先限制，已知的实收限制仍由会话拦截。
        const domain::AssemblyStart order{difficulty, form.verified, form.verified};
        return intent == Intent::Check ? session.checkAssemblyStart(generation, previous, order)
                                       : session.startAssembly(generation, previous, order);
    }
    if (form.action == QStringLiteral("confirm")) {
        const domain::AssemblyConfirmation order{difficulty, form.verified, form.cooperationVerified, timeMs};
        return intent == Intent::Check ? session.checkAssemblyConfirmation(generation, previous, order)
                                       : session.confirmAssembly(generation, previous, order);
    }
    if (form.action == QStringLiteral("cancel")) {
        const domain::AssemblyCancellation order{difficulty, form.verified, timeMs};
        return intent == Intent::Check ? session.checkAssemblyCancellation(generation, previous, order)
                                       : session.cancelAssembly(generation, previous, order);
    }
    return QStringLiteral("请选择开始、确认或取消装配。");
}

} // namespace

QString ClientViewModel::checkAssemblyOrder(const QString &context, const QString &previousId, const QString &action,
                                            int difficulty, bool verified, bool cooperationVerified,
                                            const QString &timeMs) const
{
    const AssemblyForm form{context, previousId, action, difficulty, verified, cooperationVerified, timeMs};
    return applyAssemblyForm(session_, form, Intent::Check);
}

QString ClientViewModel::submitAssemblyOrder(const QString &context, const QString &previousId, const QString &action,
                                             int difficulty, bool verified, bool cooperationVerified,
                                             const QString &timeMs)
{
    const AssemblyForm form{context, previousId, action, difficulty, verified, cooperationVerified, timeMs};
    return applyAssemblyForm(session_, form, Intent::Submit);
}

} // namespace rm27::presentation
