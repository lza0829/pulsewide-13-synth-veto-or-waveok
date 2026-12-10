// 占空比较：计数小于占空则高
module duty_compare (
    input  wire [7:0] count,
    input  wire [7:0] duty,
    output wire       high
);
    assign high = (count < duty);
endmodule
