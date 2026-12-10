`timescale 1ns/1ps
module tb_pwm_mid;
    reg clk = 0;
    reg rst_n = 0;
    reg enable = 0;
    reg load_pulse = 0;
    reg [7:0] period_cfg = 8'd16;
    reg [7:0] duty_cfg = 8'd4;
    always #5 clk = ~clk;
    wire pwm_p, pwm_n, wrap_out, sticky, a_seen, b_seen, batch_reject;
    wire [7:0] count_out, rise_count;
    wire [3:0] accepted_id;
    pwm_top dut (
        .clk(clk), .rst_n(rst_n), .enable(enable),
        .load_pulse(load_pulse), .period_cfg(period_cfg), .duty_cfg(duty_cfg), .dead_cfg(4'd0),
        .fault_pulse(1'b0), .clear_fault(1'b0),
        .pwm_p(pwm_p), .pwm_n(pwm_n), .count_out(count_out), .wrap_out(wrap_out),
        .rise_count(rise_count), .sticky(sticky), .a_seen(a_seen), .b_seen(b_seen),
        .accepted_id(accepted_id), .batch_reject(batch_reject)
    );
    initial begin
        #20 rst_n = 1;
        @(posedge clk); load_pulse = 1; @(posedge clk); load_pulse = 0;
        enable = 1;
        repeat (30) @(posedge clk);
        duty_cfg = 8'd12;
        @(posedge clk); load_pulse = 1; @(posedge clk); load_pulse = 0;
        repeat (40) @(posedge clk);
        $display("TB_PASS mid reload exercised");
        $finish;
    end
endmodule
