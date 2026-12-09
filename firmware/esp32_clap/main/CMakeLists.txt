# The detector/state machine is the same portable C that the host tests exercise.
idf_component_register(
    SRCS "main.c" "../../core/mteas_core.c"
    INCLUDE_DIRS "." "../../core"
)
