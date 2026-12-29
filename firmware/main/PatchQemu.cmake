# Keep the SDK untouched and retain the original filenames for IDF's linker mappings.
function(patch_qemu_source component source before after)
    idf_component_get_property(dir ${component} COMPONENT_DIR)
    idf_component_get_property(lib ${component} COMPONENT_LIB)
    set(original "${dir}/${source}")
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${original}")
    file(READ "${original}" code)
    string(FIND "${code}" "${before}" at)
    get_target_property(sources ${lib} SOURCES)
    if(at LESS 0 OR NOT (source IN_LIST sources OR original IN_LIST sources))
        message(FATAL_ERROR "${component}/${source} changed; review PatchQemu.cmake")
    endif()

    string(REPLACE "${before}" "${after}" code "${code}")
    get_filename_component(filename "${source}" NAME)
    set(patched "${CMAKE_CURRENT_BINARY_DIR}/qemu/${filename}")
    file(WRITE "${patched}" "#include \"Qemu.h\"\n${code}")
    list(REMOVE_ITEM sources "${source}" "${original}")
    set_property(TARGET ${lib} PROPERTY SOURCES "${sources}")
    target_sources(${lib} PRIVATE "${patched}")
    target_include_directories(${lib} PRIVATE "${CMAKE_CURRENT_LIST_DIR}")
endfunction()

set(constructor [=[static __attribute__((constructor)) void adc_hw_calibration(void)
{]=])
patch_qemu_source(esp_adc adc_common.c "${constructor}" "${constructor}
    if (IsInQemu()) {
        return;
    }")

# QEMU never sets BBPLL_CAL_DONE. Keep IDF's frequency tracking without waiting for it.
set(calibration "clk_ll_bbpll_calibration_start();")
patch_qemu_source(esp_hw_support "port/${IDF_TARGET}/rtc_clk.c" "${calibration}" "if (IsInQemu()) {
        s_cur_pll_freq = pll_freq;
        return;
    }
    ${calibration}")
