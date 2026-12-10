// 故障粘灯钩
module fault_sticky (
    input  wire clk,
    input  wire rst_n,
    input  wire fault_pulse,
    input  wire clear,
    output reg  sticky
);
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            sticky <= 1'b0;
        else if (clear)
            sticky <= 1'b0;
        else if (fault_pulse)
            sticky <= 1'b1;
    end
endmodule
