// 输出整形：把死区后的高低合成对外脚
module pwm_shaper (
    input  wire hi,
    input  wire lo,
    output wire pwm_p,
    output wire pwm_n
);
    assign pwm_p = hi;
    assign pwm_n = lo;
endmodule
