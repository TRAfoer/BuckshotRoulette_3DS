// Compiled into OS_3DS, which owns the SceneTree and the screen lifetime.
#include "scene/main/node.h"
#include "camera.h"

extern "C" int br_camera(int place, int flags, int ticks, BrView *out) {
    SceneTree *tree = SceneTree::get_singleton();
    Node *root = tree ? tree->get_current_scene() : nullptr;
    if (!root || !out) return 0;
    Variant a(place), b(flags), c(ticks);
    const Variant *args[] = { &a, &b, &c };
    Callable::CallError error;
    root->callp("drive", args, 3, error);
    if (error.error != Callable::CallError::CALL_OK) return 0;
    DisplayServer::get_singleton()->process_events();
    if (Main::iteration() || tree->get_current_scene() != root) return 0;
    const Variant result = root->callp("sample", nullptr, 0, error);
    if (error.error != Callable::CallError::CALL_OK || result.get_type() != Variant::ARRAY) return 0;
    const Array s = result;
    if (s.size() != 7) return 0;
    for (int i = 0; i < 7; ++i) {
        if (!s[i].is_num() && !(i == 3 && s[i].get_type() == Variant::BOOL)) return 0;
    }
    *out = BrView{float(s[0]), float(s[1]), float(s[2]), int(bool(s[3])),
                  int(s[4]), int(s[5]), int(s[6])};
    return 1;
}

void OS_3DS::run() {
    if (!main_loop) {
        set_exit_code(EXIT_FAILURE);
        return;
    }
    main_loop->initialize();
    SceneTree *tree = SceneTree::get_singleton();
    Node *root = tree ? tree->get_current_scene() : nullptr;
    if (root && root->has_method("drive") && root->has_method("sample")) {
        // The native loop paces frames. RasterizerDummy must not add a second sleep.
        set_low_processor_usage_mode_sleep_usec(0);
        gfxSetScreenFormat(GFX_BOTTOM, GSP_BGR8_OES);
        gfxSetDoubleBuffering(GFX_BOTTOM, false);
        gfxSwapBuffers();
        gspWaitForVBlank();
        set_exit_code(br_game());
    } else {
        set_exit_code(EXIT_FAILURE);
        fprintf(stderr, "Game.pck: camera script unavailable.\n");
    }
    main_loop->finalize();
}
