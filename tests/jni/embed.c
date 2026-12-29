/* A native application that embeds libjvm directly. No java launcher or agent. */
#include <dlfcn.h>
#include <jni.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "Embedding check failed at %d: %s\n", __LINE__, #expr); exit(1); \
} } while (0)

enum { WORKERS = 3, ARRAYS = 4096 };
static JavaVM *vm;
static jintArray shared;

static void *allocate(void *argument) {
    jint lane = *(jint *)argument;
    JNIEnv *env = NULL;
    CHECK((*vm)->GetEnv(vm, (void **)&env, JNI_VERSION_1_8) == JNI_EDETACHED);
    CHECK((*vm)->AttachCurrentThread(vm, (void **)&env, NULL) == JNI_OK);
    for (int i = 0; i < ARRAYS; i++) {
        jbyteArray block = (*env)->NewByteArray(env, 4096);
        CHECK(block);
        jbyte last = -1;
        (*env)->GetByteArrayRegion(env, block, 4095, 1, &last);
        CHECK(!(*env)->ExceptionCheck(env) && last == 0);
        last = 1;
        (*env)->SetByteArrayRegion(env, block, 4095, 1, &last);
        CHECK(!(*env)->ExceptionCheck(env));
        (*env)->DeleteLocalRef(env, block);
    }
    jint value = 0;
    (*env)->GetIntArrayRegion(env, shared, lane, 1, &value);
    CHECK(!(*env)->ExceptionCheck(env) && value == 17 + lane);
    value += ARRAYS;
    (*env)->SetIntArrayRegion(env, shared, lane, 1, &value);
    CHECK(!(*env)->ExceptionCheck(env));
    CHECK((*vm)->DetachCurrentThread(vm) == JNI_OK);
    CHECK((*vm)->GetEnv(vm, (void **)&env, JNI_VERSION_1_8) == JNI_EDETACHED);
    return NULL;
}

int main(int argc, char **argv) {
    CHECK(argc == 2);
    void *lib = dlopen(argv[1], RTLD_NOW | RTLD_GLOBAL);
    if (!lib) { fprintf(stderr, "%s\n", dlerror()); return 1; }
    jint (JNICALL *create)(JavaVM **, void **, void *) = dlsym(lib, "JNI_CreateJavaVM");
    CHECK(create);
    JavaVMOption options[] = {
        {"-Xms24m", NULL}, {"-Xmx32m", NULL}, {"-Xcheck:jni", NULL},
        {"-XX:ActiveProcessorCount=2", NULL}, {"-Xint", NULL}
    };
    JavaVMInitArgs args = {JNI_VERSION_1_8, sizeof(options) / sizeof(*options), options, JNI_FALSE};
    JNIEnv *env = NULL;
    CHECK(create(&vm, (void **)&env, &args) == JNI_OK);

    jintArray local = (*env)->NewIntArray(env, WORKERS);
    CHECK(local);
    jint lanes[WORKERS], data[WORKERS];
    pthread_t workers[WORKERS];
    for (int i = 0; i < WORKERS; i++) { lanes[i] = i; data[i] = 17 + i; }
    (*env)->SetIntArrayRegion(env, local, 0, WORKERS, data);
    CHECK(!(*env)->ExceptionCheck(env));
    shared = (*env)->NewGlobalRef(env, local);
    CHECK(shared);
    (*env)->DeleteLocalRef(env, local);
    for (int i = 0; i < WORKERS; i++)
        CHECK(pthread_create(&workers[i], NULL, allocate, &lanes[i]) == 0);
    for (int i = 0; i < WORKERS; i++) CHECK(pthread_join(workers[i], NULL) == 0);

    jclass system = (*env)->FindClass(env, "java/lang/System");
    CHECK(system);
    jmethodID gc = (*env)->GetStaticMethodID(env, system, "gc", "()V");
    CHECK(gc);
    (*env)->CallStaticVoidMethod(env, system, gc);
    CHECK(!(*env)->ExceptionCheck(env));
    (*env)->GetIntArrayRegion(env, shared, 0, WORKERS, data);
    CHECK(!(*env)->ExceptionCheck(env));
    for (int i = 0; i < WORKERS; i++) CHECK(data[i] == 17 + i + ARRAYS);
    (*env)->DeleteGlobalRef(env, shared);
    CHECK((*vm)->DestroyJavaVM(vm) == JNI_OK);
    printf("PASS embedded VM, %d attached threads, %d arrays\n", WORKERS, WORKERS * ARRAYS);
    return 0;
}
