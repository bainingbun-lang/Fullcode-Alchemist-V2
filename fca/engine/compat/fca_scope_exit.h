#ifndef FCA_SCOPE_EXIT_H
#define FCA_SCOPE_EXIT_H
#ifdef __cplusplus
template <class Body> struct FcaScopeExit {
    Body body;
    ~FcaScopeExit() { body(); }
};
template <class Body> FcaScopeExit<Body> fca_scope_exit(Body body) { return {body}; }
#endif
#endif
