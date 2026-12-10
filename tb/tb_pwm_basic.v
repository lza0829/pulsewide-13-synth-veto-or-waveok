`timescale 1ns/1ps
`include "pwm_params.vh"
module tb_pwm_basic;
    reg clk = 0;
    reg rst_n = 0;
    reg enable = 0;
    always #5 clk = ~clk;

    wire pwm_p, pwm_n, wrap_out, sticky, a_seen, b_seen, batch_reject;
    wire [7:0] count_out, rise_count;
    wire [3:0] accepted_id;

    pwm_top dut (
        .clk(clk), .rst_n(rst_n), .enable(enable),
        .load_pulse(1'b1), .period_cfg(8'd16), .duty_cfg(8'd6), .dead_cfg(4'd2),
        .fault_pulse(1'b0), .clear_fault(1'b0),
        .pwm_p(pwm_p), .pwm_n(pwm_n), .count_out(count_out), .wrap_out(wrap_out),
        .rise_count(rise_count), .sticky(sticky), .a_seen(a_seen), .b_seen(b_seen),
        .accepted_id(accepted_id), .batch_reject(batch_reject)
    );

    integer high_ticks;
    integer i;
    initial begin
        high_ticks = 0;
        #20 rst_n = 1;
        #10 enable = 1;
        // skip first settling
        repeat (8) @(posedge clk);
        for (i = 0; i < 32; i = i + 1) begin
            @(posedge clk);
            if (pwm_p) high_ticks = high_ticks + 1;
        end
        if (high_ticks > 0 && high_ticks < 32) begin
            $display("TB_PASS basic high_ticks=%0d", high_ticks);
            $finish;
        end
        $display("TB_FAIL basic high_ticks=%0d", high_ticks);
        $finish;
    end
endmodule
