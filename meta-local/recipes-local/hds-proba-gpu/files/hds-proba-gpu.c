// SPDX-License-Identifier: GPL-2.0-only
// HD Satelit: test EGL în memorie. Nu preia ieșirea video.
#define _POSIX_C_SOURCE 200809L
#include <EGL/egl.h>
#include <GLES2/gl2.h>
#include <stdio.h>
#include <string.h>
#include <syslog.h>
#include <time.h>

enum { WIDTH = 640, HEIGHT = 360, FRAMES = 240 };

static GLuint shader(GLenum type, const char *source)
{
    GLuint id = glCreateShader(type);
    GLint ok = 0;
    glShaderSource(id, 1, &source, NULL);
    glCompileShader(id);
    glGetShaderiv(id, GL_COMPILE_STATUS, &ok);
    if (!ok) {
        char log[512] = {0};
        glGetShaderInfoLog(id, sizeof log, NULL, log);
        fprintf(stderr, "shader: %s\n", log);
        glDeleteShader(id);
        return 0;
    }
    return id;
}

static void frame(GLint uniform, unsigned green)
{
    glClear(GL_COLOR_BUFFER_BIT);
    glUniform3f(uniform, 1 - green, green, 0);
    glDrawArrays(GL_TRIANGLES, 0, 3);
    glFinish();
}

static int verify(unsigned green)
{
    GLubyte center[4] = {0}, edge[4] = {0};
    glReadPixels(WIDTH / 2, HEIGHT / 2, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, center);
    glReadPixels(0, 0, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, edge);
    return center[green] > 245 && center[1 - green] < 10 && center[2] < 10
        && edge[0] < 10 && edge[1] < 10 && edge[2] > 245;
}

int main(void)
{
    const EGLint config[] = {
        EGL_SURFACE_TYPE, EGL_PBUFFER_BIT, EGL_RENDERABLE_TYPE, EGL_OPENGL_ES2_BIT,
        EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_NONE
    };
    const EGLint size[] = { EGL_WIDTH, WIDTH, EGL_HEIGHT, HEIGHT, EGL_NONE };
    const EGLint es[] = { EGL_CONTEXT_CLIENT_VERSION, 2, EGL_NONE };
    const GLfloat xy[] = { -0.8f, -0.8f, 0.8f, -0.8f, 0, 0.8f };
    EGLDisplay display = eglGetDisplay(EGL_DEFAULT_DISPLAY);
    EGLSurface surface = EGL_NO_SURFACE;
    EGLContext context = EGL_NO_CONTEXT;
    EGLConfig cfg;
    EGLint n, major, minor;
    GLint linked = 0;
    struct timespec start, end;
    int rc = 1;
    const char *stage = "eglInitialize";
    openlog("hds-proba-gpu", LOG_PID, LOG_USER);
    if (display == EGL_NO_DISPLAY || !eglInitialize(display, &major, &minor))
        goto done;
    stage = "eglChooseConfig";
    if (!eglBindAPI(EGL_OPENGL_ES_API) || !eglChooseConfig(display, config, &cfg, 1, &n) || n != 1)
        goto done;
    stage = "eglCreatePbufferSurface";
    surface = eglCreatePbufferSurface(display, cfg, size);
    if (surface == EGL_NO_SURFACE)
        goto done;
    stage = "context GLES";
    context = eglCreateContext(display, cfg, EGL_NO_CONTEXT, es);
    if (context == EGL_NO_CONTEXT || !eglMakeCurrent(display, surface, surface, context))
        goto done;

    const char *renderer = (const char *)glGetString(GL_RENDERER);
    const char *version = (const char *)glGetString(GL_VERSION);
    const char *vendor = (const char *)glGetString(GL_VENDOR);
    stage = "glGetString";
    if (!renderer || !version || !vendor)
        goto done;
    stage = "shader";
    GLuint vs = shader(GL_VERTEX_SHADER, "attribute vec2 p; void main(){gl_Position=vec4(p,0.,1.);}");
    GLuint fs = shader(GL_FRAGMENT_SHADER,
        "precision mediump float; uniform vec3 c; void main(){gl_FragColor=vec4(c,1.);}");
    if (!vs || !fs)
        goto done;
    GLuint program = glCreateProgram();
    glAttachShader(program, vs);
    glAttachShader(program, fs);
    glBindAttribLocation(program, 0, "p");
    glLinkProgram(program);
    glGetProgramiv(program, GL_LINK_STATUS, &linked);
    if (!linked)
        goto done;
    glUseProgram(program);
    GLint color = glGetUniformLocation(program, "c");
    if (color < 0)
        goto done;
    glViewport(0, 0, WIDTH, HEIGHT);
    glClearColor(0, 0, 1, 1);
    glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 0, xy);
    glEnableVertexAttribArray(0);
    stage = "pixeli";
    for (unsigned i = 0; i < 2; ++i) {
        frame(color, i);
        if (!verify(i) || glGetError() != GL_NO_ERROR)
            goto done;
    }
    if (strcmp(vendor, "ARM") || !strstr(renderer, "Mali-G31")) {
        fprintf(stderr, "GPU incompatibil: %s %s, pixeli=OK\n", vendor, renderer);
        stage = "GPU incompatibil";
        goto done;
    }
    stage = "cronometrare";
    if (clock_gettime(CLOCK_MONOTONIC, &start))
        goto done;
    for (unsigned i = 0; i < FRAMES; ++i)
        frame(color, i & 1);
    if (clock_gettime(CLOCK_MONOTONIC, &end) || !verify((FRAMES - 1) & 1) || glGetError() != GL_NO_ERROR)
        goto done;
    double seconds = end.tv_sec - start.tv_sec + (end.tv_nsec - start.tv_nsec) * 1e-9;
    if (seconds <= 0)
        goto done;
    char line[512];
    snprintf(line, sizeof line, "%s %s | EGL %d.%d | %s | pbuffer %dx%d pixeli=OK | %d cadre %.6f s %.2f FPS",
             vendor, renderer, major, minor, version, WIDTH, HEIGHT, FRAMES, seconds, FRAMES / seconds);
    puts(line);
    syslog(LOG_INFO, "%s", line);
    rc = 0;
done:
    if (rc) {
        EGLint error = eglGetError();
        fprintf(stderr, "%s: EGL=0x%x\n", stage, error);
        syslog(LOG_ERR, "%s: EGL=0x%x", stage, error);
    }
    if (display != EGL_NO_DISPLAY) {
        eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
        if (context != EGL_NO_CONTEXT)
            eglDestroyContext(display, context);
        if (surface != EGL_NO_SURFACE)
            eglDestroySurface(display, surface);
        eglTerminate(display);
    }
    closelog();
    return rc;
}
