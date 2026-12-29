#include "NativeRoots.h"

/* One producer and consumer, both on the Java main thread. */
static jobject strong;
static jweak weak;

JNIEXPORT void JNICALL Java_NativeRoots_hold(JNIEnv *env, jclass type, jbyteArray bytes) {
    (void)type;
    strong = (*env)->NewGlobalRef(env, bytes);
    if (strong) weak = (*env)->NewWeakGlobalRef(env, bytes);
}

JNIEXPORT jbyteArray JNICALL Java_NativeRoots_take(JNIEnv *env, jclass type) {
    (void)type;
    jobject local = (*env)->NewLocalRef(env, strong);
    (*env)->DeleteGlobalRef(env, strong);
    strong = NULL;
    return local;
}

JNIEXPORT jboolean JNICALL Java_NativeRoots_weakIsClear(JNIEnv *env, jclass type) {
    (void)type;
    jboolean cleared = weak && (*env)->IsSameObject(env, weak, NULL);
    (*env)->DeleteWeakGlobalRef(env, weak);
    weak = NULL;
    return cleared;
}

JNIEXPORT jlong JNICALL Java_NativeRoots_critical(JNIEnv *env, jclass type, jintArray array) {
    (void)type;
    jsize n = (*env)->GetArrayLength(env, array);
    jint *data = (*env)->GetPrimitiveArrayCritical(env, array, NULL);
    if (!data) return -1;
    /* No blocking, allocation or other JNI calls while the array is pinned. */
    jlong sum = 0;
    for (jsize i = 0; i < n; ++i) sum += data[i]++;
    (*env)->ReleasePrimitiveArrayCritical(env, array, data, 0);
    return sum;
}

JNIEXPORT jint JNICALL Java_NativeRoots_arrays(JNIEnv *env, jclass type, jint n) {
    (void)type;
    for (jint i = 0; i < n; ++i) {
        jbyteArray a = (*env)->NewByteArray(env, 256);
        if (!a) return i;
        (*env)->DeleteLocalRef(env, a);
    }
    return n;
}
