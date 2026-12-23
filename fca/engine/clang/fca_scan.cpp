#include "clang/AST/ASTConsumer.h"
#include "clang/AST/RecursiveASTVisitor.h"
#include "clang/Frontend/CompilerInstance.h"
#include "clang/Frontend/FrontendAction.h"
#include "clang/Lex/Lexer.h"
#include "clang/Tooling/CompilationDatabase.h"
#include "clang/Tooling/Tooling.h"
#include "llvm/Support/JSON.h"
#include "llvm/Support/raw_ostream.h"
#include <memory>
#include <set>
#include <string>
#include <vector>

using namespace clang;

static std::string Root;
static unsigned Counter = 0;

static const std::set<std::string> PathFunctions = {
    "fopen", "fopen_s", "_wfopen", "freopen", "remove", "rename", "CreateFileA", "CreateFileW",
    "DeleteFileA", "DeleteFileW", "LoadImageA", "LoadImageW", "PlaySoundA", "PlaySoundW", "sndPlaySoundA"};

class SehSearch : public RecursiveASTVisitor<SehSearch> {
public:
    bool Nested = false, Leave = false, Return = false;
    bool VisitSEHTryStmt(SEHTryStmt *) { Nested = true; return true; }
    bool VisitSEHLeaveStmt(SEHLeaveStmt *) { Leave = true; return true; }
    bool VisitReturnStmt(ReturnStmt *) { Return = true; return true; }
};

class Visitor : public RecursiveASTVisitor<Visitor> {
public:
    explicit Visitor(ASTContext &Context) : Context(Context), Sources(Context.getSourceManager()) {}

    bool VisitSEHTryStmt(SEHTryStmt *Try) {
        CharSourceRange Whole = fileRange(Try->getSourceRange());
        if (Whole.isInvalid()) return true;
        SehSearch Inside, Handler;
        Inside.TraverseStmt(Try->getTryBlock());
        if (SEHFinallyStmt *Finally = Try->getFinallyHandler()) {
            Handler.TraverseStmt(Finally->getBlock());
            if (Inside.Nested) return true;
            if (!Context.getLangOpts().CPlusPlus) return refuse("seh-finally", Whole, "needs C++");
            if (Inside.Leave) return refuse("seh-finally", Whole, "__leave has no translation");
            if (Handler.Nested || Handler.Return) return refuse("seh-finally", Whole, "control flow inside __finally");
            std::string Body = text(Try->getTryBlock()->getSourceRange());
            std::string After = text(Finally->getBlock()->getSourceRange());
            if (Body.empty() || After.empty()) return refuse("seh-finally", Whole, "block comes from a macro");
            std::string Name = "fca_scope_" + std::to_string(Whole.getBegin().getRawEncoding());
            emit("seh-finally", Whole, "{ auto " + Name + " = fca_scope_exit([&]() " + After + "); " + Body + " }", "");
        } else {
            return refuse("seh-except", Whole, "__except catches hardware faults");
        }
        return true;
    }

    bool VisitCallExpr(CallExpr *Call) {
        const FunctionDecl *Callee = Call->getDirectCallee();
        if (!Callee || !Callee->getIdentifier() || !PathFunctions.count(Callee->getName().str())) return true;
        if (isa<CXXMethodDecl>(Callee) || inProject(Callee)) return true;
        if (!Callee->getDeclContext()->getRedeclContext()->isTranslationUnit() && !Callee->isInStdNamespace())
            return true;
        for (unsigned Index = 0; Index < Call->getNumArgs() && Index < Callee->getNumParams(); ++Index) {
            QualType Type = Callee->getParamDecl(Index)->getType();
            if (Type->isPointerType() && Type->getPointeeType()->isAnyCharacterType()) path(Call->getArg(Index));
        }
        return true;
    }

    bool VisitCXXConstructExpr(CXXConstructExpr *Construct) {
        std::string Type = Construct->getConstructor()->getParent()->getNameAsString();
        if (Type == "basic_ifstream" || Type == "basic_ofstream" || Type == "basic_fstream")
            for (Expr *Argument : Construct->arguments()) path(Argument);
        return true;
    }

private:
    ASTContext &Context;
    SourceManager &Sources;

    bool inProject(const FunctionDecl *Function) {
        for (const FunctionDecl *Declaration : Function->redecls()) {
            auto Entry = Sources.getFileEntryRefForID(Sources.getFileID(Sources.getExpansionLoc(Declaration->getLocation())));
            if (Entry && !relative(Entry->getName()).empty()) return true;
        }
        return false;
    }

    void path(Expr *Argument) {
        Expr *Value = Argument->IgnoreParenImpCasts();
        if (auto *Reference = dyn_cast<DeclRefExpr>(Value))
            if (auto *Variable = dyn_cast<VarDecl>(Reference->getDecl()))
                if (Variable->getInit()) Value = Variable->getInit()->IgnoreParenImpCasts();
        if (auto *List = dyn_cast<InitListExpr>(Value))
            if (List->getNumInits() == 1) Value = List->getInit(0)->IgnoreParenImpCasts();
        auto *Literal = dyn_cast<StringLiteral>(Value);
        if (!Literal) return;
        for (unsigned Index = 0; Index < Literal->getNumConcatenated(); ++Index) {
            SourceLocation Start = Literal->getStrTokenLoc(Index);
            CharSourceRange Range = fileRange(SourceRange(Start, Start));
            if (Range.isInvalid()) continue;
            std::string Token = slice(Range);
            if (Token.find("R\"") != std::string::npos) continue;
            std::string Fixed;
            for (size_t At = 0; At < Token.size(); ++At) {
                if (Token[At] == '\\' && At + 1 < Token.size()) {
                    if (Token[At + 1] == '\\') Fixed += '/';
                    else { Fixed += Token[At]; Fixed += Token[At + 1]; }
                    ++At;
                } else {
                    Fixed += Token[At];
                }
            }
            if (Fixed != Token) emit("path-literal", Range, Fixed, "");
        }
    }

    CharSourceRange fileRange(SourceRange Range) {
        CharSourceRange File = Lexer::makeFileCharRange(CharSourceRange::getTokenRange(Range), Sources, Context.getLangOpts());
        if (File.isInvalid()) return File;
        auto Entry = Sources.getFileEntryRefForID(Sources.getFileID(File.getBegin()));
        if (!Entry || relative(Entry->getName()).empty()) return CharSourceRange();
        return File;
    }

    std::string relative(llvm::StringRef Name) {
        llvm::SmallString<256> Real;
        if (llvm::sys::fs::real_path(Name, Real)) return "";
        llvm::StringRef Full = Real;
        if (!Full.consume_front(Root) || !Full.consume_front("/")) return "";
        return Full.str();
    }

    std::string slice(CharSourceRange Range) {
        return Lexer::getSourceText(Range, Sources, Context.getLangOpts()).str();
    }

    std::string text(SourceRange Range) {
        CharSourceRange File = fileRange(Range);
        return File.isInvalid() ? "" : slice(File);
    }

    bool refuse(const std::string &Rule, CharSourceRange Range, const std::string &Reason) {
        emit(Rule, Range, "", Reason);
        return true;
    }

    void emit(const std::string &Rule, CharSourceRange Range, const std::string &New, const std::string &Refused) {
        auto Entry = Sources.getFileEntryRefForID(Sources.getFileID(Range.getBegin()));
        llvm::json::Object Finding{
            {"rule", Rule},
            {"file", relative(Entry->getName())},
            {"offset", static_cast<int64_t>(Sources.getFileOffset(Range.getBegin()))},
            {"line", static_cast<int64_t>(Sources.getSpellingLineNumber(Range.getBegin()))},
            {"old", llvm::json::fixUTF8(slice(Range))},
            {"new", llvm::json::fixUTF8(New)},
            {"refused", Refused}};
        llvm::outs() << llvm::json::Value(std::move(Finding)) << "\n";
    }
};

class Consumer : public ASTConsumer {
public:
    void HandleTranslationUnit(ASTContext &Context) override {
        Visitor(Context).TraverseDecl(Context.getTranslationUnitDecl());
    }
};

class Action : public ASTFrontendAction {
public:
    std::unique_ptr<ASTConsumer> CreateASTConsumer(CompilerInstance &, llvm::StringRef) override {
        return std::make_unique<Consumer>();
    }
};

int main(int argc, const char **argv) {
    if (argc < 4 || std::string(argv[3]) != "--") {
        llvm::errs() << "usage: fca-scan ROOT SOURCE -- compiler arguments\n";
        return 2;
    }
    llvm::SmallString<256> Real;
    if (llvm::sys::fs::real_path(argv[1], Real)) return 2;
    Root = std::string(Real);
    std::vector<std::string> Arguments(argv + 4, argv + argc);
    tooling::FixedCompilationDatabase Database(".", Arguments);
    tooling::ClangTool Tool(Database, {argv[2]});
    Tool.setPrintErrorMessage(false);
    Tool.run(tooling::newFrontendActionFactory<Action>().get());
    return 0;
}
