/* platform mount: game floor lives under /kernel-arcade/ */
(function(){var f=window.fetch.bind(window);window.fetch=function(u,o){if(typeof u==="string"&&u.indexOf("/api/")===0)u="/kernel-arcade"+u;return f(u,o);};})();
